# Pocket TTS

CPU-only, OpenAI-compatible speech synthesis for the internal AI platform. The
[chart values](values.yaml) are the source of truth for the pinned images,
resource limits and cache size. Argo CD discovers this chart with the other
platform workloads. The 5 GiB Longhorn claim retains downloaded model and voice
assets if the application is deleted; it is not a backup.

The server is [Polyglot TTS 0.9.1](https://github.com/nosdave/Polyglot-TTS),
which bundles Pocket TTS 4.0.1 and a CPU-only PyTorch build. Its image is pinned
to a multi-platform digest and has an ARM64 image. The full English
`english_2026-10` model and `eponine` voice load at startup. Hugging Face hosts
the model; first startup needs outbound access and can take considerably longer
than later starts. The current public model does not require a token. No GPU,
NPU, LLM or Windows service is required.

Polyglot 0.9.1 can silently substitute the default voice when another preset is
requested. [voice_fix.py](files/voice_fix.py) loads and caches requested built-in
presets instead and rejects paths and URLs. Recheck this workaround and the
server API before changing the image. An authenticated proxy exposes only
speech, voice discovery and model discovery; the backend listens on loopback.
One synthesis request is admitted at a time; concurrent requests receive HTTP
429. The proxy allows 115 seconds for a response and Music Assistant permits
120 seconds. Set Music Assistant's format to MP3; WAV, Opus and FLAC are also
supported, but AAC is not. The single advertised model ID is `polyglot-1`;
the server uses the configured English model regardless of the supplied ID.

## Provisioning

Create `platform/pocket-tts/secret.shh.yaml` locally using the following shape
(the file is ignored and must never be committed). Generate the API key with
`openssl rand -hex 32`, store it in the normal password manager, and replace
the placeholder in the local file. The proxy accepts exactly 64 lowercase hex
characters.

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: pocket-tts-auth
  namespace: pocket-tts
type: Opaque
stringData:
  api-key: REPLACE_WITH_64_LOWERCASE_HEX_CHARACTERS
```

Create the namespace if needed, apply the secret using the repository's normal
manual secret workflow, then sync the application through Argo CD. A missing or
invalid secret prevents the proxy from starting. After changing the secret,
restart the deployment: the proxy configuration is generated on pod startup.

## Clients

- Base URL: `https://tts.lab.paultibbetts.uk/v1`
- API key: the value stored in the `pocket-tts-auth` secret / password manager
- Model: `polyglot-1`
- Voice: `eponine` (other built-in voices are listed at `/v1/audio/voices`)
- Format: MP3; normal speed

In Music Assistant's **OpenAI Text-to-speech** plugin, enter the base URL and
API key, select `polyglot-1` and `eponine`, and select MP3. If the UI does not
populate a model or voice selector, enter these identifiers manually where
available. Its [plugin documentation](https://www.music-assistant.io/plugins/openai_tts/)
explains the client settings.

For an interactive shell test, put the key in `TTS_API_KEY` without saving it
to shell history, then run:

```sh
curl --fail --silent --show-error \
  -H "Authorization: Bearer $TTS_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"polyglot-1","voice":"eponine","input":"Good morning, and welcome to the show.","response_format":"mp3"}' \
  https://tts.lab.paultibbetts.uk/v1/audio/speech -o speech.mp3
```

Check pod health and restart persistence, then test from the Apps VM and measure
cold start, warm synthesis time, audio duration, CPU and peak memory on the RK1.
The 1 GiB request and 2 GiB limit are starting estimates, not measured RK1
capacity. In particular, verify that a 15–30 second presenter script completes
well inside the client's timeout before relying on AI Radio. Node scheduling is
not restricted to the 32 GiB RK1.
