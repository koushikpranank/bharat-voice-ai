export function preferredMicrophone(
  devices: Pick<MediaDeviceInfo, "deviceId" | "kind" | "label">[],
) {
  const virtual =
    /steam|streaming|virtual|stereo mix|cable|loopback|monitor|noise.cancell/i;
  const inputs = devices.filter(
    (device) =>
      device.kind === "audioinput" &&
      !["default", "communications"].includes(device.deviceId),
  );
  const defaultLabel = devices
    .find(
      (device) => device.kind === "audioinput" && device.deviceId === "default",
    )
    ?.label.replace(/^default\s*-\s*/i, "");
  const physicalDefault = defaultLabel
    ? inputs.find(
        (device) =>
          device.label === defaultLabel && !virtual.test(device.label),
      )
    : undefined;
  if (physicalDefault) return physicalDefault.deviceId;
  return (
    inputs.find((device) =>
      /microphone array|realtek|built.in|internal microphone/i.test(
        device.label,
      ),
    )?.deviceId ||
    inputs.find((device) => device.label && !virtual.test(device.label))
      ?.deviceId ||
    ""
  );
}

export function sampleLevel(samples: Float32Array) {
  return Math.sqrt(
    samples.reduce((sum, value) => sum + value * value, 0) /
      Math.max(1, samples.length),
  );
}

export function recordingIssue(
  bytes: number,
  durationMs: number,
  measured: boolean,
  maximumLevel: number,
) {
  if (!bytes)
    return "The microphone returned an empty recording. Choose another microphone and try again.";
  if (durationMs < 700)
    return "The recording was too short. Record for at least one second.";
  if (measured && maximumLevel < 0.00001)
    return "No microphone sound was captured. Choose your physical microphone above, check that it is unmuted, and try again.";
  return null;
}
