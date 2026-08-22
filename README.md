# NEXORA Labs

Build a visually stunning, premium enterprise AI SaaS frontend for a product called NEXORA.

NEXORA is an AI-powered Product Intelligence platform for industrial commerce. It transforms fragmented and messy industrial product data into structured, normalized, validated and commerce-ready product intelligence.

CORE DESIGN DIRECTION:

Create a futuristic, premium, technical and sophisticated interface.

The UI should feel like:

- A high-end AI infrastructure startup

- Enterprise data intelligence software

- Modern developer tooling

- Premium B2B SaaS

- Technically impressive and trustworthy

DO NOT make it look like a generic admin dashboard or a typical college project.

VISUAL STYLE:

- Extremely polished dark mode as the primary experience

- Also provide a beautiful light mode

- Add a clearly visible theme toggle in the sidebar/header

- Dark mode should use near-black / deep charcoal backgrounds

- Use subtle electric blue / violet / cyan accent lighting

- Use tasteful gradients

- Subtle glassmorphism where appropriate

- Thin borders

- Soft shadows

- Elegant cards

- High-quality typography

- Excellent spacing

- Strong visual hierarchy

- Subtle glow effects around important interactive elements

- Minimal but sophisticated animations

- Smooth hover states

- Smooth page transitions

- Micro-interactions on buttons, cards and status indicators

IMPORTANT:

Do NOT overuse gradients, neon colors, glass effects or animations.

The result must remain professional and enterprise-grade.

BRANDING:

Brand:

NEXORA

Tagline:

"AI-Powered Product Intelligence for Industrial Commerce"

Create a sophisticated NEXORA logo/wordmark using typography and a minimal geometric symbol.

Use the branding consistently throughout the application.

LAYOUT:

Create a persistent premium sidebar.

Sidebar:

- NEXORA logo

- Dashboard

- Ingestion

- Products

- Review Queue

- Evaluation

- Export

- Settings

Bottom of sidebar:

- Theme toggle

- User profile

TOP HEADER:

- Breadcrumb

- Search

- Notifications

- User avatar

DASHBOARD:

Create a cinematic but professional analytics dashboard.

Hero section:

"Product Intelligence, Automated."

Subtitle:

"Transform fragmented industrial product data into trusted, commerce-ready intelligence."

Primary CTA:

"Enrich Products"

Secondary CTA:

"View Evaluation"

Metrics cards:

- Products Processed

- Commerce Ready

- Needs Review

- LOV Compliance

Each card should have:

- Large metric

- Percentage change

- Small contextual description

- Subtle visual indicator

Create beautiful charts for:

- Processing volume

- Validation status

- Attribute completeness

- LOV/UOM compliance

Add a "Recent Enrichment Jobs" table.

PRODUCT INGESTION:

Create a beautiful drag-and-drop upload experience.

Large central upload zone with:

"Drop your catalogue here"

Support:

CSV

XLSX

Show:

- File name

- File size

- Rows detected

- Validation status

CTA:

"Start Enrichment"

When processing:

show a sophisticated pipeline visualization:

INGEST

→ EXTRACT

→ NORMALIZE

→ VALIDATE

→ ENRICH

→ READY

Each stage should have a status indicator.

PRODUCT INTELLIGENCE:

Create a premium product detail page.

Top:

Manufacturer logo/name

Brand

MPN

Product title

Validation status

Overall confidence score

Create sections:

CLASSIFICATION

ATTRIBUTES

COMMERCE CONTENT

EVIDENCE

DIGITAL ASSETS

For every attribute display:

Attribute Name

Raw Value

Normalized Value

UOM

Confidence

Validation status

Example:

Voltage Rating

120 volts → 120 V

99% confidence

✓ LOV compliant

Make confidence visually intuitive.

EVIDENCE:

Create an elegant evidence panel.

Example:

Voltage Rating

120 V

Source:

Manufacturer documentation

Evidence:

"Rated voltage: 120 volts"

Confidence:

96%

Show a "View Source" button.

HUMAN REVIEW:

Create a sophisticated review queue.

Each review card should clearly show:

WHY THIS NEEDS REVIEW

Field

AI Value

Expected/Allowed Value

Confidence

Evidence

Actions:

Approve

Edit

Reject

Use different visual states for:

VALID

WARNING

NEEDS REVIEW

INVALID

EVALUATION:

This page is extremely important.

Create an impressive evaluation dashboard showing actual measurable system performance.

Metrics:

- Required Field Completion

- Attribute Normalization

- LOV Compliance

- UOM Compliance

- Validation Rate

- Human Review Rate

Include:

- Accuracy charts

- Compliance charts

- Processing performance

- Field-level breakdown

Add a section:

"Evaluation Dataset"

with:

Products evaluated

Fields evaluated

Validation checks performed

Clearly design this as an engineering evaluation dashboard, not marketing analytics.

EXPORT:

Create an elegant export interface.

Options:

JSON

CSV

Filters:

Approved

Needs Review

All Products

CTA:

"Export Catalogue"

PRODUCT TABLE:

Create a powerful searchable/filterable product table.

Columns:

Product

Manufacturer

MPN

Category

Attributes

Confidence

Validation

Last Updated

Use badges and compact status indicators.

INTERACTIONS:

Add:

- Tooltips

- Hover states

- Dropdowns

- Search

- Filters

- Sort controls

- Tabs

- Modals where appropriate

- Toast notifications

- Loading states

- Empty states

- Error states

DARK/LIGHT MODE:

Implement a real theme toggle.

Dark mode:

Premium near-black enterprise aesthetic with subtle blue/violet/cyan accents.

Light mode:

Clean white/off-white workspace with subtle blue accents and excellent contrast.

Both themes must look intentionally designed.

Do NOT simply invert colors.

RESPONSIVENESS:

Desktop-first because this is an enterprise data platform, but ensure tablet and mobile layouts remain usable.

MOCK DATA:

Use realistic industrial products:

- Dishwashers

- Pipe fittings

- Valves

- Pumps

- Industrial motors

Use realistic product attributes and validation states.

ARCHITECTURE:

Create reusable React components.

Keep pages modular.

Keep mock data separated from UI components.

Structure the frontend so it can later consume REST APIs from a FastAPI backend.

IMPORTANT:

This is FRONTEND ONLY for now.

Do NOT implement real Gemini API calls.

Do NOT implement MongoDB.

Do NOT implement authentication.

Do NOT invent a backend.

Focus heavily on visual quality, UX, polish and professional presentation.

The final result should be something I could confidently show to:

- Hackathon judges

- Recruiters

- FAANG interviewers

- Enterprise software engineers

It should look like a serious product, not a student dashboard.

This project was built with [Lovable](https://lovable.dev).

## Build with Lovable

Continue developing this project in the [Lovable editor](https://lovable.dev/projects/47191ef6-6eef-4c2e-bcbc-09256d3d0db5).

- **Ship faster**: describe what you want to build and Lovable handles the code.
- **Stay in sync**: every change made in Lovable is committed straight to this repository.
- **Full ownership**: this code is yours. Push to `main` on GitHub and your changes sync back into Lovable, ready for your next prompt.

## Development

Prefer working locally? You need Node.js and npm — [install with nvm](https://github.com/nvm-sh/nvm#installing-and-updating).

```sh
git clone <this-repository-url>
cd <repository-name>
npm i
npm run dev
```
