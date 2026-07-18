# A1 Voice TTS Selection Contract

This component is a fail-closed selection contract, not an active speech
synthesizer. It prevents a development candidate, noncommercial model, robotic
fallback, or weekly discovery result from becoming A1's production Armenian
voice without exact rights, artifact, listening, pronunciation, latency, and
Linux certification evidence.

The production provider map is deliberately empty. AVoice, the newer Armenian
SpeechT5 `TTS_NB_2`, the earlier SpeechT5 checkpoint, and Chatterbox are local
evaluation candidates only. AVoice also remains blocked on documented training
data rights and GPL distribution review. None is represented as production
quality. Run `make voice-tts-validate` after any selection change.
