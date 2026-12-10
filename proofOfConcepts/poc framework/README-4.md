# COCO – RAG Chatbot Proof of Concept

> A source-grounded Retrieval-Augmented Generation (RAG) chatbot that helps newcomers find essential information about living in The Hague.

![Python](https://img.shields.io/badge/Python-3.x-blue)
![LlamaIndex](https://img.shields.io/badge/LlamaIndex-RAG-orange)
![Status](https://img.shields.io/badge/status-proof%20of%20concept-yellow)

## Table of Contents

- [Overview](#overview)
- [Technology Stack](#technology-stack)
- [Architecture](#architecture)
- [Retrieval Approaches](#retrieval-approaches)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Evaluation](#evaluation)
- [Limitations](#limitations)
- [Project Goal](#project-goal)

## Overview

COCO is a newcomer-support platform designed to help people access essential information about living in The Hague.

This proof of concept implements a RAG chatbot using the [LlamaIndex](https://www.llamaindex.ai/) framework. The chatbot retrieves relevant information from a collection of documents and uses a language model to generate context-based answers with source references.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| LlamaIndex | RAG framework for document indexing and retrieval |
| ChromaDB | Vector database for storing and retrieving document embeddings |
| Sentence Transformers | Generates embeddings using `all-MiniLM-L6-v2` |
| Ollama | Runs the local language model |
| Llama 3.1 8B | Generates answers using retrieved context |
| BM25 | Keyword-based retrieval implementation |
| CSV / JSON | Stores source information, documents and evaluation data |

## Architecture

The project uses LlamaIndex to manage the retrieval and generation workflow.

```mermaid
flowchart LR
    A[Document Collection] --> B[Preprocessing]
    B --> C[Chunking]
    C --> D[Embedding Generation]
    D --> E[(ChromaDB)]
    F[User Question] --> G[Retrieval]
    E --> G
    G --> H[Answer Generation<br/>Llama 3.1 8B via Ollama]
    H --> I[Answer + Sources]
```

### RAG Workflow

1. **Document Collection** – Information is collected from official websites and relevant sources about living in The Hague.
2. **Data Preprocessing** – Documents are cleaned and prepared for indexing.
3. **Chunking** – Documents are divided into smaller chunks to improve retrieval.
4. **Embedding Generation** – Sentence Transformers converts text chunks into numerical vector representations.
5. **Vector Storage** – ChromaDB stores the embeddings and associated document metadata.
6. **Retrieval** – LlamaIndex retrieves relevant chunks based on the user's question.
7. **Answer Generation** – Ollama runs Llama 3.1 8B to generate an answer using the retrieved context.
8. **Source Attribution** – The chatbot displays the sources used to generate its response.

## Retrieval Approaches

The proof of concept explores two retrieval strategies, providing a basis for comparing keyword-based and semantic retrieval:

| Approach | How it works |
|---|---|
| **BM25 Retrieval** | Finds relevant documents based on keyword matching. |
| **Vector Retrieval** | Uses semantic embeddings to find information based on the meaning of the query. |

## Project Structure

```text
poc framework/
│
├── data/
│   ├── raw/
│   ├── raw_backup/
│   ├── processed/
│   └── github_dataset/
│
├── rag/
│   ├── collect_data.py
│   ├── clean_data.py
│   ├── chunk_documents.py
│   ├── inspect_data.py
│   ├── coco_rag.py
│   ├── coco_chatbot.py
│   ├── bm25_retriever.py
│   ├── evaluate_bm25.py
│   └── llamaindex_retriever.py
│
└── README.md
```

## Getting Started

### Prerequisites

- Python
- [Ollama](https://ollama.com/)
- Llama 3.1 8B model
- Required Python packages (see `requirements.txt`)

### Installation

1. **Pull the language model**

   ```bash
   ollama pull llama3.1:8b
   ```

2. **Install Python dependencies**

   ```bash
   pip install -r requirements.txt
   ```

### Usage

Run the RAG chatbot:

```bash
python rag/coco_chatbot.py
```

> **Note:** The exact setup and execution commands should be checked against the final project scripts and dependency files.

## Evaluation

The chatbot was tested using 15 predefined newcomer questions covering:

- Municipal registration and BSN
- Health insurance and healthcare
- Housing
- Banking
- Education and Dutch language courses
- Public transport
- Social integration
- Employment and everyday life

### Metrics

| Metric | Description |
|---|---|
| Top-3 Hit Rate | Measures whether relevant information appears among the top three retrieved results. |
| Answer Accuracy | Evaluates whether the generated answer correctly addresses the question. |
| Correct-Citation Share | Measures whether citations support the claims made in the answer. |

### Initial Findings

The initial evaluation showed that the chatbot could retrieve relevant sources and generate useful answers. However, some responses included unsupported claims, incorrectly generalized eligibility requirements, or provided irrelevant follow-up questions.

### Planned Improvements

- [ ] Improve answer faithfulness to retrieved context
- [ ] Strengthen citation accuracy
- [ ] Reduce unsupported claims
- [ ] Improve handling of insufficient information
- [ ] Compare BM25 and semantic retrieval using the same evaluation questions

## Limitations

This is an experimental proof of concept. Responses may contain inaccuracies and should **not** be treated as official legal, immigration, healthcare or administrative advice. Users should verify important information through the official sources provided.

## Project Goal

The goal is to develop a reliable, source-grounded RAG chatbot that helps newcomers access accurate and relevant information about relocating to and living in The Hague.
