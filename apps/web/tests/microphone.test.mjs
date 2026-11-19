import assert from "node:assert/strict";
import { test } from "node:test";
import { preferredMicrophone, recordingIssue, sampleLevel } from "../.test/microphone.js";

test("physical Realtek input is preferred over a silent virtual/default device", () => {
  const inputs = [
    {kind:"audioinput",deviceId:"default",label:"Default - Steam Streaming Microphone"},
    {kind:"audioinput",deviceId:"steam",label:"Microphone (Steam Streaming Microphone)"},
    {kind:"audioinput",deviceId:"realtek",label:"Microphone Array (Realtek(R) Audio)"},
  ];
  assert.equal(preferredMicrophone(inputs), "realtek");
  assert.equal(preferredMicrophone([{kind:"audioinput",deviceId:"usb",label:"USB Microphone"},inputs[1]]), "usb");
  assert.equal(preferredMicrophone([{kind:"audioinput",deviceId:"unknown",label:""}]), "");
  assert.equal(preferredMicrophone([{kind:"audioinput",deviceId:"default",label:"Default - Headset (EarPods)"},inputs[2],{kind:"audioinput",deviceId:"headset",label:"Headset (EarPods)"}]), "headset");
});

test("the input meter measures actual captured samples", () => {
  assert.equal(sampleLevel(new Float32Array(128)), 0);
  assert.ok(Math.abs(sampleLevel(new Float32Array([.1,-.1,.1,-.1])) - .1) < 1e-6);
});

test("empty, too-short and fully silent captures stop before transcription", () => {
  assert.match(recordingIssue(0, 10000, true, .1), /empty/);
  assert.match(recordingIssue(500, 100, true, .1), /too short/);
  assert.match(recordingIssue(1000, 16000, true, 0), /No microphone sound/);
  assert.equal(recordingIssue(1000, 5000, true, .001), null);
  assert.equal(recordingIssue(1000, 5000, false, 0), null);
});
