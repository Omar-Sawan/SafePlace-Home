# Architecture and design choices

React browser / Flutter Android
-> authenticated FastAPI APIs
-> validated intent or manual action
-> device/schedule service
-> SQLite transaction and simulated adapter receipt
-> synchronized state, command history and Android updates.

Ollama listens only on localhost. The model extracts one schema-constrained intent;
the backend enforces capabilities, client ownership, confirmation, idempotency and
expiry. Operational success messages come from execution results, not generated
prose. A conservative ambiguity/negation guard can refuse a model interpretation.
Existing safety monitoring is independent and remains usable during AI outages.

No RAG/vector database is needed: current device states and schedules come from
tools/SQLite, and readings come from the source snapshot. Manuals could be added as
read-only retrieval later. Statistical sensor forecasting and the language model
are distinct; no sensor anomaly model was trained in this upgrade.

HTTP was selected for the small Pi command foundation to avoid an extra MQTT
broker. Physical execution remains uncommissioned. The SQLite atomic simulation
model is not a claim of exactly-once physical movement. A future physical adapter
must use stable command IDs, deduplication and actual state feedback; a network ACK
alone is insufficient.

## New code

- backend/app/home_store.py: SQLite migration, registry, command receipts, scheduler.
- backend/app/assistant.py: local structured model extraction and labeled shortcuts.
- backend/app/home_routes.py: authenticated APIs, client ownership, chat orchestration.
- backend/app/pi_home_adapter.py: optional bounded HTTP simulation-service adapter.
- dashboard/src/HomeAssistant.tsx and home.css: assistant/device/schedule/history UI.
- mobile/lib/home_assistant.dart: four Android assistant views, including Arabic text.
- mobile/android/.../AlertMonitorService.kt: deduplicated home-outcome notifications.
- raspberry-pi/network-service/home_commands.py: separate simulated command service.
- models/models.lock.json: model digest, quantization and tested runtime/profile.
- scripts/setup_ai.py and model_bundle.py: verified download and offline transfer.

Home API prefix is /api/home: state, commands, commands/{id}/confirm,
devices/{id}/online, schedules, schedules/{id}, chat, ai and notifications.
Existing /api endpoints retain their original compatibility contract.

## Research and reuse

Reviewed on 29-30 November 2026:

1. Home Assistant Ollama integration:
   https://www.home-assistant.io/integrations/ollama/
   Relevant idea: expose a limited device-control tool set to a local conversation
   model. We retained the existing application rather than installing HA Core.
2. Home-LLM by acon96:
   https://github.com/acon96/home-llm
   Relevant idea: a local home-domain model/integration. Its code/models have their
   own notices (LICENSES.txt). No Home-LLM code or model weights were copied.
3. llama.cpp server:
   https://github.com/ggml-org/llama.cpp/tree/master/tools/server
   Alternative lightweight runtime and structured-output reference. We selected
   Ollama because it was installed and has model management/offline transfer.
4. Ollama structured outputs:
   https://docs.ollama.com/capabilities/structured-outputs
   Used its JSON-schema request interface with Pydantic validation.
5. Qwen official GGUF model repository:
   https://huggingface.co/Qwen/Qwen3-4B-GGUF
   Qwen model license: Apache-2.0. Ollama runtime: MIT. Bundled runtime libraries
   retain their accompanying license/notice files.

Candidates considered: Qwen3 1.7B Q4 offers a smaller download but was not separately
benchmarked; Qwen3 4B Q4 was selected after real local tests. Full GPU loading was
not used: the tested primary profile offloads only 20 layers to fit the budget.
CPU-only operation was also tested. No Home Assistant-specific fine-tuned model or
additional orchestration framework was required.
