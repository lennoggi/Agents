# Agents
Tools to work with AI agents, and more

## Description
- `agent_client_server`: Split an agent's client from its server into separate Docker containers and connect to a remote LLM
- `agent_security_tests`: Run security tests on an agent and/or its environment and log the results
- `cluster_api`: [FastAPI](https://fastapi.tiangolo.com)-based web dashboard providing a basic interface to a remote HPC cluster. The following main endpoints are exposed:
  - [#TODO] `cluster-docs`: Cluster user guide
  - [#TODO] `viz`: Remote data visuzlization portal
  - `ai-chat`: Chat with a remote vLLM instance [FastAPI](https://fastapi.tiangolo.com).
  **TODO:** add an AI agent endpoint
- `http_tests`: HTTP client/server communication tests
- `open_ssh_tunnel_vllm.sh`: Open an SSH tunnel to a remote compute node running [vLLM](https://vllm.ai)
- `vllm_run`: Scripts to run LLMs through vLLM
- `vllm_install`: Scripts to install vLLM
- `vllm_rag_eval`: A simple RAG pipeline with evaluation harness
