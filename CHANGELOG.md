# Changelog

## [0.2.0](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/compare/poise-v0.1.0...poise-v0.2.0) (2026-12-06)


### Features

* **api:** add layered package structure and FastAPI app serving API, health probes and Gradio UI ([67b797e](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/67b797e7190c7a2c7ac5110fd1f5aa493643c2d0))
* **api:** add session, turn and debrief routes on mounted app ([f23e7d8](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/f23e7d86f8e2a07e04ee239c5dbb6b37f7f3f91b))
* **core:** add config, logging, llm client, session store and role cards ([2b0698d](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/2b0698d16bb56640b81e5cd78e85de8796197ded))
* **core:** add negotiation engine, drills and coach debrief ([b0fe879](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/b0fe8797bf08c772058f7fa8d615dac22a612e7a))
* **core:** add speech metrics with unit tests ([1493c99](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/1493c9990f00ae08a72f8f47aa6c47bb6864bf6a))
* **core:** add Whisper transcription with ZeroGPU and CPU fallback ([cbd8454](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/cbd84541426667a65e5f45df4fb4448805a682d6))
* **core:** persist sessions to private HF dataset ([8dd761a](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/8dd761a086107e03cd0aadd3e9c9d8a289a8e806))
* Gradio SDK + ZeroGPU Space with all three pillars ([6526f9b](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/6526f9b28c87a08e35536bb48f731103c917a392))
* **ui:** add Arena, Calm & Slow, Leader Voice and History tabs ([5b284f8](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/5b284f874b8ca03afaa17c7d442a048bb33e2e6c))


### Bug Fixes

* **core:** measure speech over speaking time on a monotonic timeline ([9372ab6](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/9372ab65ea41c8a7cff42cbfb474bd17c6530fdd))
* **deps:** let the Space supply its own spaces version ([9baedfe](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/9baedfef018774b41c2a9322740be080d71b0196))
* **deps:** let the Space supply its own spaces version ([d77fee2](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/d77fee25c54ad2b3c76f0e4ce55af3622618e0cc))
* **deps:** lock with the gradio extras the Space installs ([eed1c36](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/eed1c36a9f4322307c20a2d824133c87f50f18f9))
* **deps:** lock with the gradio extras the Space installs ([c6ef26b](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/c6ef26bc1f156f3203fecec02a4f3785b294f8f5))
* **deps:** unblock CI and pin torch for ZeroGPU ([096a412](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/096a4123aa5bece139d96330bdf0beeffc4ef03b))
* **docker:** install CPU-only torch explicitly ([9993305](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/9993305b86249c138c6bbddc2bd65ece7cf64a31))
* **space:** unblock CI and pin torch for ZeroGPU ([2f401b2](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/2f401b2f8cb3a24294ff664636798e2a325623c6))


### Documentation

* add refactor plan for Gradio SDK and ZeroGPU ([4fdc74c](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/4fdc74c41273d7654df4625d69b27a09d9d2b94e))
* add refactor plan for Gradio SDK and ZeroGPU ([b4ce501](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/b4ce501e40e9582f2c0701e07bc69c55fef989b4))
* architecture framework, design patterns, ADR 0002 and Space README ([89ac684](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/89ac684f72be14b50f97115b68061a616550c869))
* describe FastAPI and Docker runtime ([a69c97e](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/a69c97ec45875b6bdb1148afeddb7ed16e89e740))
* document delivery lifecycle, contributing guide and security policy ([3e22b50](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/3e22b50ef3e7189a53a4d6296f1a0790383e546e))
* propose POISE architecture for three pillars with GitHub and Hugging Face publishing ([c635268](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/c635268627d3664f3d4cbe8c9577810088e0f98e))
* propose POISE architecture for three pillars with GitHub and Hugging Face publishing ([3ece780](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/3ece78013ef6c6edb10811d61663f9f217901420))
* rewrite README with pillars, status, stack and roadmap ([b9cfbd2](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/b9cfbd29c7a195072d89509be2605c68e48e4031))
* rewrite README with pillars, status, stack and roadmap ([b769272](https://github.com/mgashi/POISE-Practice-of-Influence-Speech-Executive-presence-/commit/b76927298023951c82f435c632cda2d0663d15de))
