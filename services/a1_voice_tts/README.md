# A1 Voice TTS Selection Contract

This component is a fail-closed selection contract, not an active speech
synthesizer. It prevents a development candidate, noncommercial model, robotic
fallback, or weekly discovery result from becoming A1's production Armenian
voice without exact rights, artifact, listening, pronunciation, latency, and
Linux certification evidence.

The production provider map is deliberately empty. The current open Armenian
SpeechT5 model remains a local evaluation candidate; it is not represented as
production-quality. Run `make voice-tts-validate` after any selection change.
