# NEXORA

## AI-Powered Product Intelligence for Industrial Commerce

NEXORA transforms messy supplier catalogues into structured, normalized, validated, and commerce-ready product data.

Industrial suppliers often provide product information across inconsistent CSV/XLSX files with different naming conventions, units, attribute structures, missing values, and technical terminology. NEXORA acts as an intelligence layer between raw supplier data and downstream commerce systems.

**Raw Supplier Data → AI Extraction → Normalization → Validation → Human Review → Commerce-Ready Data**

---

## Problem

Industrial product catalogues are difficult to use directly because product information is rarely standardized.

A single catalogue may contain:

* Different names for the same attribute
* Inconsistent units of measurement
* Missing or incomplete specifications
* Free-text technical descriptions
* Supplier-specific terminology
* Different column structures across files
* Values that require normalization before they can be reliably compared

This creates a significant data-quality bottleneck for industrial commerce platforms.

Manual cataloguing and attribute mapping are slow, difficult to scale, and prone to inconsistencies.

NEXORA addresses this problem by automating the transformation from raw supplier data into structured product intelligence while keeping human review in the loop for uncertain results.

---

## Solution

NEXORA provides an end-to-end product intelligence pipeline that processes supplier catalogues and converts them into standardized product records.

### Core workflow

```text
Supplier Catalogue
       |
       v
File Ingestion
       |
       v
Schema Profiling
       |
       v
Attribute Mapping
       |
       v
AI Extraction
       |
       v
Normalization
       |
       v
Validation
       |
       v
Confidence Scoring
       |
       v
Human Review
       |
       v
Commerce-Ready Product Data
       |
       v
Export
```

The system combines AI-based extraction with deterministic validation and normalization rules rather than treating generated AI output as automatically trustworthy.

---

# Key Capabilities

## 1. Catalogue Ingestion

NEXORA accepts supplier catalogues in:

* CSV
* XLSX

The ingestion layer profiles the incoming file and identifies its structure before enrichment begins.

---

## 2. AI-Powered Attribute Extraction

Technical product information can be buried inside supplier descriptions or inconsistently structured columns.

NEXORA uses Gemini to identify and extract relevant product attributes from supplier data and convert them into structured product records.

Example:

```text
Supplier Data

"Heavy duty stainless steel valve,
DN50, pressure rating 16 bar"

              ↓

Structured Product

Product Type: Valve
Material: Stainless Steel
Nominal Diameter: 50 mm
Pressure Rating: 16 bar
```

---

## 3. Attribute Normalization

Supplier terminology is not always consistent.

For example:

```text
"SS"
"Stainless Steel"
"St. Steel"
```

can represent the same underlying concept.

NEXORA normalizes such values into a consistent representation so that product information becomes easier to search, compare, validate, and consume downstream.

---

## 4. UOM Normalization

Technical specifications frequently contain different representations of the same measurement.

Examples:

```text
10 mm
1 cm
0.01 m
```

NEXORA provides a normalization layer for units of measurement so that equivalent values can be represented consistently.

---

## 5. Controlled Vocabulary / LOV Normalization

Supplier values can contain variations that should map to a controlled vocabulary.

The normalization layer helps convert supplier-specific values into standardized representations suitable for structured commerce data.

---

## 6. Validation Engine

AI-generated data is not automatically considered valid.

NEXORA applies validation rules to the resulting product records to identify issues such as:

* Missing required attributes
* Invalid values
* Inconsistent formats
* Invalid units
* Schema violations
* Low-confidence extraction

This creates a separation between **AI generation** and **data trust**.

---

## 7. Confidence and Evidence

NEXORA is designed around the principle that AI output should be explainable and reviewable.

Each extracted attribute can be associated with confidence information and supporting evidence, allowing uncertain records to be identified instead of silently entering the final catalogue.

---

## 8. Human Review

Low-confidence or invalid records can be routed to the Review Queue.

The reviewer can inspect the extracted information and take actions such as:

```text
Approve
Edit
Reject
```

This creates a human-in-the-loop workflow for cases where automated processing should not be trusted blindly.

---

## 9. Product Intelligence Dashboard

The dashboard provides visibility into the catalogue processing workflow and the resulting product data.

The interface includes:

* Processing overview
* Product statistics
* Enrichment status
* Validation information
* Review activity
* Pipeline metrics

---

## 10. Search and Product Exploration

Processed products can be explored through the Products section.

The interface is designed around structured product records rather than raw supplier rows, making technical information easier to inspect and consume.

---

## 11. Evaluation

NEXORA treats data quality as a measurable part of the pipeline.

The evaluation layer provides visibility into metrics such as:

* Field completion
* Attribute normalization
* LOV compliance
* UOM compliance
* Validation rate
* Human-review rate

The objective is not simply to generate more data, but to generate **usable and trustworthy product data**.

---

## 12. Export

Commerce-ready data can be prepared for downstream workflows through standard export formats.

Supported output formats include:

* CSV
* JSON
* XML

The delivery layer is intended to provide standardized product information that can be consumed by commerce, PIM, ERP, or other downstream systems.

---

# Architecture

```text
                         NEXORA
                            |
              +-------------+-------------+
              |                           |
        React Frontend              FastAPI Backend
              |                           |
              |                    Ingestion Layer
              |                           |
              |                    Profiling Layer
              |                           |
              |                    Mapping Layer
              |                           |
              |                      Gemini AI
              |                           |
              |                 Extraction / Enrichment
              |                           |
              |                  Normalization Layer
              |                           |
              |                   Validation Engine
              |                           |
              |                  Confidence / Review
              |                           |
              |                       MongoDB
              |                           |
              +-------------+-------------+
                            |
                         Export
                            |
                  CSV / JSON / XML
```

---

# Technology Stack

## Frontend

* React
* TypeScript
* Vite
* TanStack Router
* Tailwind CSS
* Lucide Icons

## Backend

* Python
* FastAPI
* Pydantic
* Pandas

## AI

* Google Gemini API
* Google GenAI SDK

## Database

* MongoDB

## Deployment

* Vercel for frontend deployment
* FastAPI backend deployment compatible with cloud hosting
* MongoDB / MongoDB Atlas for persistent storage

---

# Project Structure

```text
NexoraAI/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routes/
│   │   │       └── pipeline.py
│   │   │
│   │   ├── core/
│   │   │   └── config.py
│   │   │
│   │   ├── services/
│   │   │   ├── delivery.py
│   │   │   ├── gemini.py
│   │   │   ├── pipeline.py
│   │   │   ├── repository.py
│   │   │   └── validation.py
│   │   │
│   │   └── main.py
│   │
│   └── tests/
│       └── validate_pipeline.py
│
├── src/
│   ├── components/
│   ├── data/
│   ├── lib/
│   │   └── api.ts
│   └── routes/
│       ├── dashboard.tsx
│       ├── ingestion.tsx
│       ├── products.tsx
│       ├── review-queue.tsx
│       ├── evaluation.tsx
│       ├── export.tsx
│       └── settings.tsx
│
├── package.json
├── vite.config.*
└── README.md
```

---

# End-to-End Example

Consider a supplier catalogue containing:

```text
Product Name | Description | Voltage | Weight
```

with inconsistent supplier data.

NEXORA processes the catalogue through the following stages:

### Input

```text
Raw supplier CSV/XLSX
```

### Profile

```text
File structure
Columns
Rows
Attribute candidates
```

### Extract

```text
Technical attributes
Product specifications
Structured values
```

### Normalize

```text
Attribute names
Units
Controlled values
Supplier terminology
```

### Validate

```text
Required fields
Allowed values
Data types
Business rules
```

### Review

```text
Low-confidence records
Validation failures
Human corrections
```

### Output

```text
Structured product records
```

### Delivery

```text
CSV / JSON / XML
```

---

# Design Philosophy

NEXORA is built around three principles:

## AI proposes

AI handles the difficult task of interpreting unstructured and inconsistent supplier information.

## Rules verify

Deterministic normalization and validation rules provide structure and consistency around AI-generated output.

## Humans approve

Uncertain or invalid records are surfaced for human review instead of being silently accepted.

```text
AI Proposes → Rules Verify → Humans Approve
```

This approach combines the scalability of AI with the reliability required for structured commerce data.

---

# MVP Status

The current MVP demonstrates the core product intelligence workflow through:

* Supplier catalogue ingestion
* CSV/XLSX support
* Schema profiling
* AI enrichment pipeline
* Product extraction
* Normalization
* Validation
* Confidence/review workflow
* Product exploration
* Evaluation dashboard
* Export workflow
* Responsive web interface
* Dark/light interface support

The architecture is intentionally modular so that additional ingestion formats, validation rules, enrichment models, and downstream integrations can be added without redesigning the entire system.

---

# Roadmap

### Current

```text
CSV/XLSX
   ↓
AI Product Enrichment
   ↓
Normalization
   ↓
Validation
   ↓
Human Review
   ↓
Structured Export
```

### Next

```text
PDF catalogue ingestion
        ↓
Multi-source product validation
        ↓
Supplier-specific intelligence
        ↓
ERP / PIM integrations
        ↓
Continuous catalogue updates
```

### Long-term Vision

NEXORA aims to become an AI-native product intelligence layer for industrial commerce — helping organizations transform fragmented supplier information into standardized, trusted, machine-readable product data.

---

# Running Locally

## Frontend

```bash
npm install
npm run dev
```

The Vite development server will start locally.

## Backend

```bash
cd backend

python -m venv .venv

# Windows
.venv\Scripts\activate

pip install -r requirements.txt

python -m uvicorn app.main:app
```

The FastAPI application will be available locally on port `8000`.

---

# Environment Variables

Create the required environment configuration for the backend.

Example:

```env
GEMINI_API_KEY=your_gemini_api_key
MONGODB_URI=your_mongodb_connection_string
```

Never commit production credentials or API keys to the repository.

---

# API Overview

The backend exposes API endpoints for the core product workflow, including:

```text
/api/ingestion/upload
/api/products
/api/export/delivery
```

FastAPI also provides an interactive API documentation interface during local development.

---

# Live Prototype

Live prototype:

https://nexora-ai-opal-tau.vercel.app/

The deployed prototype demonstrates the NEXORA product experience and core frontend workflow.

---

# Repository

Source code:

https://github.com/shanvii18/NexoraAI

---

# Why NEXORA

Industrial commerce does not only have a search problem.

It has a **product understanding problem**.

Before a product can be reliably searched, compared, recommended, quoted, or purchased, its underlying information needs to be structured and trustworthy.

NEXORA addresses that foundational layer:

```text
Messy Supplier Data
        ↓
     NEXORA
        ↓
Structured Product Intelligence
        ↓
Commerce-Ready Data
```

**NEXORA turns product data chaos into commerce-ready intelligence.**
