# Bug Triage Multi-Agent System

A LangGraph-based multi-agent system that triages incoming bug reports end-to-end: validating issues, classifying severity, generating reproduction steps, and delegating to the right owner. Powered by a local Ollama LLM (`qwen2.5:3b` by default) so the entire pipeline runs offline. Built for the CTSE Assignment II coursework — see `docs/IMPLEMENTATION_PLAN.md` for the full design and phase-by-phase build plan.
