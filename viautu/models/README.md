# Model files / Modelbestanden

| File | Used for | Source | License |
|---|---|---|---|
| `std.rnnn` | Neural noise reduction (FFmpeg `arnndn`), default model | Original model bundled with [Xiph RNNoise](https://github.com/xiph/rnnoise), via [richardpl/arnndn-models](https://github.com/richardpl/arnndn-models) | BSD-3-Clause, © Mozilla, Jean-Marc Valin, Xiph.Org Foundation |
| `cb.rnnn` | Neural noise reduction, "conjoined-burgers" model (general signal, recording noise) | [GregorR/rnnoise-models](https://github.com/GregorR/rnnoise-models), via [richardpl/arnndn-models](https://github.com/richardpl/arnndn-models) | The author states the models are not subject to copyright |
| `dnsmos_sig_bak_ovr.onnx` | Speech quality rating (DNSMOS P.835) for the quality meter and AI tuning | [microsoft/DNS-Challenge](https://github.com/microsoft/DNS-Challenge/tree/master/DNSMOS) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), © Microsoft Corporation |

DNSMOS: C. K. A. Reddy, V. Gopal, R. Cutler, "DNSMOS P.835: A non-intrusive perceptual objective speech
quality metric to evaluate noise suppressors", ICASSP 2022. The file is redistributed unmodified.

The voice activity detector (Silero VAD) and Whisper models are not stored here: they come with the
`faster-whisper` package, or are downloaded by it on first use.
