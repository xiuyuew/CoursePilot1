# CoursePilot

An Agentic Coursework Assistant for Students.

## Project Overview

CoursePilot is a local AI agent prototype for academic support. It is designed as a coursework assistant that helps students interact with Moodle-style course information and library-style learning resources through an agentic workflow.

The system supports:

- checking Moodle-style coursework information
- retrieving the latest feedback
- searching related library resources
- handling multi-step academic requests
- supporting short-term session memory and follow-up questions
- generating lightweight study-plan suggestions

This version uses a local LLM through Docker and Ollama. The current demo setup explicitly uses **qwen3:4b**.

## Core Features

- Moodle assignments, feedback, announcements, and materials retrieval
- Library resources and availability checking
- Multi-step academic task support
- Session-based short-term memory
- Follow-up question handling
- Lightweight study-plan generation
- Local LLM integration with Docker and Ollama
- Hybrid routing for improved performance and demo stability

## Two External Tools (MCP-based)

CoursePilot uses at least two distinct external tools, both implemented with MCP-compatible servers.

### 1. Moodle MCP Server

Supports:
- coursework feedback lookup
- assignment lookup
- announcement lookup
- learning materials lookup

### 2. Library MCP Server

Supports:
- related resource search
- book/resource lookup
- availability and location retrieval

## Agent Architecture

CoursePilot follows a simple agent workflow:

1. **Planner / Router**
   - interprets the user query
   - decides whether the request should go through direct shortcut routing or the local LLM reasoning path
   - determines whether Moodle tools, library tools, or both are needed

2. **Tool Use**
   - retrieves structured coursework information from local Moodle-style data
   - retrieves learning resources from local library-style data

3. **Memory**
   - stores session context
   - supports short-term memory across turns
   - supports follow-up questions such as “What about the second one?”

4. **Responder**
   - generates a grounded user-facing response based on tool outputs
   - uses tool results and memory context to return concise academic support answers

## Hybrid Routing Strategy

To improve performance and UX, CoursePilot uses a **hybrid routing strategy**.

For high-confidence coursework queries, the system uses direct tool routing instead of always invoking the local LLM first. This is used for high-frequency demo scenarios such as:

- assignment lookup
- latest feedback lookup
- feedback + related resource recommendation
- follow-up selection such as “What about the second one?”
- feedback-based study-plan generation

For more open-ended or less structured questions, the system still retains the local LLM as a fallback reasoning layer.

This design improves response speed and stability while preserving flexibility for more varied questions.

## Local LLM Setup

This project uses a local Ollama model running in Docker.

### Prerequisites

- Python 3.10+
- Docker Desktop
- Ollama Docker container
- Local Ollama model: **qwen3:4b**

## Project Structure

```text
CoursePilot/
├── app.py
├── README.md
├── requirements.txt
├── agent/
│   ├── __init__.py
│   ├── llm_client.py
│   ├── mcp_client.py
│   ├── memory.py
│   ├── orchestrator.py
│   ├── planner.py
│   └── responder.py
├── data/
│   ├── library_data.json
│   └── moodle_data.json
├── mcp_servers/
│   ├── __init__.py
│   ├── library_mcp_server.py
│   └── moodle_mcp_server.py
├── tools/
│   ├── __init__.py
│   ├── library_server.py
│   └── moodle_server.py
└── tests/
    ├── test_library_tool.py
    ├── test_memory.py
    └── test_moodle_tool.py
```

## Installation

Install the required Python packages:

```bash
pip install -r requirements.txt
```

## How to Run

### 1. Start Docker Desktop

Make sure Docker Desktop is running.

### 2. Start the Ollama container

```bash
docker run -d -v ollama:/root/.ollama -p 11434:11434 --name ollama ollama/ollama
```

If the container already exists, make sure it is running:

```bash
docker ps
```

### 3. Download / start the local model

The first time only, run:

```bash
docker exec -it ollama ollama run qwen3:4b
```

After the model finishes loading, you can type a short test message and then exit with:

```text
/bye
```

### 4. Launch the Gradio app

On Windows PowerShell:

```bash
py -3 app.py
```

Then open the local Gradio URL shown in the terminal, usually:

```text
http://127.0.0.1:7860
```

## Example Demo Queries

Use the following queries for demonstration:

- Check the latest feedback for COM6104 and recommend two related resources.
- What about the second one?
- Check my feedback and give me a study plan for today.

Additional working examples:

- Check the latest feedback for COM6101.
- What assignments do I have for COM6102?
- What assignments do I have for COM6003?

## Test Coverage

The project includes basic unit tests for:

- Moodle tool retrieval
- Library tool retrieval
- Session memory update and clearing

Example test command:

```bash
pytest tests
```

## Current Limitations

- This version uses local structured datasets rather than real university systems.
- Memory is session-based short-term memory only.
- High-frequency coursework queries are optimized through shortcut routing, while broader open-ended questions still depend on the local LLM fallback path.
- The project is a coursework prototype rather than a production system.

## Demo Highlights

This system demonstrates:

- agentic workflow design
- multi-tool coordination
- MCP-based tool integration
- short-term memory
- local LLM integration with **qwen3:4b**
- feedback-based study support
- performance optimization through hybrid routing

## Authors

CoursePilot was developed as a coursework prototype for **COM6104 Topics in Data Science and Artificial Intelligence**.