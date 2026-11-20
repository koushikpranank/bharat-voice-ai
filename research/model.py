"""New reference-conditioned flow acoustic model. All learned weights initialize randomly."""
import math

import torch
from torch import nn

LANGUAGES = ["te-IN", "kn-IN", "ml-IN", "hi-IN", "ta-IN"]


def feature_extractor(config):
    if config.get("feature_kind", "legacy_htk_power") == "legacy_htk_power":
        return MelFeatures(config["sample_rate"], config["n_fft"], config["hop_length"], config["n_mels"])
    from research.vocoder import BigVGANMel, validate_frontend
    validate_frontend(config)
    return BigVGANMel()


def encode_text(text):
    # UTF-8 bytes preserve every configured script without an English-only vocabulary.
    return [1, *[byte+3 for byte in text.encode("utf-8")], 2]


class MelFeatures(nn.Module):
    def __init__(self, sample_rate=16000, n_fft=512, hop_length=200, n_mels=80):
        super().__init__()
        self.n_fft, self.hop_length = n_fft, hop_length
        self.register_buffer("window", torch.hann_window(n_fft))
        low, high = 0., 2595*math.log10(1+sample_rate/2/700)
        hz = 700*(10**(torch.linspace(low, high, n_mels+2)/2595)-1)
        bins = torch.linspace(0, sample_rate/2, n_fft//2+1)
        triangles = torch.minimum((bins[None]-hz[:-2,None])/(hz[1:-1,None]-hz[:-2,None]),
                                  (hz[2:,None]-bins[None])/(hz[2:,None]-hz[1:-1,None])).clamp(min=0)
        self.register_buffer("filters", triangles)

    def forward(self, waveform):
        spectrum = torch.stft(waveform, self.n_fft, self.hop_length, window=self.window,
                              return_complex=True, center=True).abs().square()
        return torch.log((self.filters @ spectrum).clamp(min=1e-5)).transpose(-2,-1)


class ReferenceEncoder(nn.Module):
    def __init__(self, mels, hidden, strict_masking=False):
        super().__init__()
        self.network = nn.Sequential(nn.Conv1d(mels, hidden, 5, padding=2), nn.GELU(),
                                     nn.Conv1d(hidden, hidden, 3, padding=1), nn.GELU())
        self.output = nn.Linear(hidden*2, hidden)
        self.strict_masking = strict_masking

    def forward(self, mel, lengths):
        # Mask before and after the convolutions: padding cannot act as reference speech.
        mask = torch.arange(mel.size(1), device=mel.device)[None] < lengths[:,None]
        features = (mel*mask[:,:,None]).transpose(1,2)
        if self.strict_masking:
            for layer in self.network:
                features = layer(features)*mask[:,None]
        else:
            features = self.network(features)
        features = features.transpose(1,2)
        count = lengths[:,None].clamp(min=1)
        mean = (features*mask[:,:,None]).sum(1)/count
        variance = (((features-mean[:,None])**2)*mask[:,:,None]).sum(1)/count
        return self.output(torch.cat([mean, variance.clamp(min=1e-6).sqrt()], dim=-1))


class BharatFlow(nn.Module):
    def __init__(self, config, speakers):
        super().__init__()
        h = config["hidden"]
        self.config = config
        self.text_embedding = nn.Embedding(259, h, padding_idx=0)
        self.text_position = nn.Embedding(config["max_text_tokens"], h)
        self.frame_position = nn.Embedding(config["max_frames"], h)
        self.language = nn.Embedding(len(config.get("languages", LANGUAGES)), h)
        self.text_encoder = nn.TransformerEncoder(nn.TransformerEncoderLayer(h, config["heads"], h*4,
                                                  dropout=.1, batch_first=True, norm_first=True), config["layers"])
        self.reference_encoder = ReferenceEncoder(config["n_mels"], h, config.get("strict_reference_masking", False))
        self.time = nn.Sequential(nn.Linear(1, h), nn.SiLU(), nn.Linear(h, h))
        self.input = nn.Linear(config["n_mels"], h)
        self.decoder = nn.TransformerDecoder(nn.TransformerDecoderLayer(h, config["heads"], h*4,
                                               dropout=.1, batch_first=True, norm_first=True), config["layers"])
        self.output = nn.Linear(h, config["n_mels"])
        self.duration = nn.Sequential(nn.Linear(h*2, h), nn.SiLU(), nn.Linear(h, 1))
        self.speaker_classifier = nn.Linear(h, max(1, speakers))

    def condition(self, text, languages, reference, reference_lengths):
        text_mask = text == 0
        position = self.text_position(torch.arange(text.size(1), device=text.device))[None]
        encoded = self.text_encoder(self.text_embedding(text)+position+self.language(languages)[:,None],
                                    src_key_padding_mask=text_mask)
        speaker = self.reference_encoder(reference, reference_lengths)
        pooled = (encoded*(~text_mask)[:,:,None]).sum(1)/(~text_mask).sum(1, keepdim=True).clamp(min=1)
        log_duration = self.duration(torch.cat([pooled, speaker], dim=-1)).squeeze(-1)
        log_duration = log_duration+(~text_mask).sum(1).float().log()
        return encoded, text_mask, speaker, log_duration

    def velocity(self, x, time, condition, lengths):
        encoded, text_mask, speaker, _ = condition
        frame_mask = torch.arange(x.size(1), device=x.device)[None] >= lengths[:,None]
        frames = self.input(x)+self.frame_position(torch.arange(x.size(1), device=x.device))[None]
        if self.config.get("monotonic_text_hint",False):
            # A coarse monotonic prior; attention may learn nonuniform phone timing.
            # Inference uses predicted audio length, never a target recording's timing.
            text_lengths = (~text_mask).sum(1)
            position = ((torch.arange(x.size(1),device=x.device)[None]+.5)/lengths[:,None]
                        *text_lengths[:,None]-.5).clamp(min=0)
            position = torch.minimum(position,(text_lengths-1)[:,None])
            lower = position.floor().long()
            upper = torch.minimum(lower+1,(text_lengths-1)[:,None])
            start = encoded.gather(1,lower[:,:,None].expand(-1,-1,encoded.size(-1)))
            end = encoded.gather(1,upper[:,:,None].expand(-1,-1,encoded.size(-1)))
            frames = frames+start+(position-lower)[:,:,None]*(end-start)
        frames = frames+speaker[:,None]+self.time(time[:,None])[:,None]
        decoded = self.decoder(frames, encoded, tgt_key_padding_mask=frame_mask, memory_key_padding_mask=text_mask)
        return self.output(decoded).masked_fill(frame_mask[:,:,None], 0)

    def loss(self, batch):
        target, lengths = batch["target"], batch["target_lengths"]
        text = batch["text"]
        if self.training and self.config.get("text_condition_dropout", 0):
            dropped = torch.rand(len(text),device=text.device) < self.config["text_condition_dropout"]
            empty = torch.zeros_like(text)
            empty[:,0], empty[:,1] = 1, 2
            text = torch.where(dropped[:,None], empty, text)
        condition = self.condition(text, batch["language"], batch["reference"], batch["reference_lengths"])
        time = torch.rand(len(target), device=target.device)
        noise = torch.randn_like(target)
        mixed = (1-time[:,None,None])*noise+time[:,None,None]*target
        estimate = self.velocity(mixed, time, condition, lengths)
        valid = torch.arange(target.size(1), device=target.device)[None] < lengths[:,None]
        flow = (((estimate-(target-noise))**2)*valid[:,:,None]).sum()/(valid.sum()*target.size(-1))
        duration = nn.functional.mse_loss(condition[-1], lengths.float().log())
        identity = nn.functional.cross_entropy(self.speaker_classifier(condition[2]), batch["speaker"])
        consistency = torch.zeros((), device=target.device)
        if self.config.get("reference_consistency_weight", 0):
            target_identity = self.reference_encoder(target, lengths)
            consistency = (1-nn.functional.cosine_similarity(condition[2].float(),target_identity.float())).mean()
        # The separate same-speaker utterance is mandatory in the data loader.
        # Speaker classification is a training aid, not an independent identity score.
        return (flow+.1*duration+.05*identity+self.config.get("reference_consistency_weight", 0)*consistency,
                {"flow": flow.detach(), "duration": duration.detach(), "speaker": identity.detach(),
                 "reference_consistency": consistency.detach()})

    @torch.no_grad()
    def sample(self, text, languages, reference, reference_lengths, steps=32):
        self.eval()
        condition = self.condition(text, languages, reference, reference_lengths)
        guidance = self.config.get("guidance_scale", 1.)
        unconditional = None
        if guidance != 1.:
            empty = torch.zeros_like(text)
            empty[:,0], empty[:,1] = 1, 2
            unconditional = self.condition(empty, languages, reference, reference_lengths)
        lengths = condition[-1].exp().round().long().clamp(min=16, max=self.config["max_frames"])
        x = torch.randn(len(text), int(lengths.max()), self.config["n_mels"], device=text.device)
        for step in range(steps):
            time = torch.full((len(text),), step/steps, device=text.device)
            velocity = self.velocity(x, time, condition, lengths)
            if unconditional is not None:
                baseline = self.velocity(x, time, unconditional, lengths)
                velocity = baseline+guidance*(velocity-baseline)
            x = x+velocity/steps
        return x, lengths
