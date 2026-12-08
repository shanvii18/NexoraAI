/**
 * Mock domain data for NEXORA.
 * Shaped to mirror a future FastAPI REST contract so pages can swap
 * these constants for fetch calls without touching UI components.
 */

export type ValidationStatus = "valid" | "warning" | "needs_review" | "invalid";

export interface Attribute {
  name: string;
  raw: string;
  normalized: string;
  uom?: string;
  confidence: number;
  status: ValidationStatus;
  lov?: boolean;
  group: "classification" | "attributes" | "commerce";
}

export interface Evidence {
  field: string;
  value: string;
  source: string;
  snippet: string;
  confidence: number;
  url: string;
}

export interface Product {
  id: string;
  title: string;
  manufacturer: string;
  brand: string;
  mpn: string;
  category: string;
  unspsc: string;
  attributeCount: number;
  completeAttributes: number;
  confidence: number;
  status: ValidationStatus;
  updated: string;
  description: string;
  attributes: Attribute[];
  evidence: Evidence[];
  assets: { name: string; type: string; size: string }[];
}

const attr = (
  name: string,
  raw: string,
  normalized: string,
  confidence: number,
  status: ValidationStatus,
  group: Attribute["group"],
  uom?: string,
  lov = true,
): Attribute => ({
  name,
  raw,
  normalized,
  confidence,
  status,
  group,
  lov,
  ...(uom !== undefined ? { uom } : {}),
});

export const products: Product[] = [
  {
    id: "prd-84120",
    title: "24 in. Front Control Built-In Dishwasher, 44 dBA, Stainless Steel Tub",
    manufacturer: "Bosch Home Appliances",
    brand: "Bosch",
    mpn: "SHXM4AY55N",
    category: "Commercial Kitchen / Dishwashers",
    unspsc: "52141505",
    attributeCount: 42,
    completeAttributes: 41,
    confidence: 0.97,
    status: "valid",
    updated: "2026-08-21T09:12:00Z",
    description:
      "Built-in dishwasher with third rack, PrecisionWash sensors and a stainless steel tub rated at 44 dBA for low-noise commercial pantry installations.",
    attributes: [
      attr(
        "Product Category",
        "dishwasher, built in",
        "Built-In Dishwasher",
        0.99,
        "valid",
        "classification",
      ),
      attr("UNSPSC Code", "52141505", "52141505", 1, "valid", "classification"),
      attr("Voltage Rating", "120 volts", "120", 0.99, "valid", "attributes", "V"),
      attr("Amperage", "12A", "12", 0.98, "valid", "attributes", "A"),
      attr("Sound Level", "44 dba", "44", 0.96, "valid", "attributes", "dBA"),
      attr("Width", '23.5"', "596.9", 0.97, "valid", "attributes", "mm"),
      attr("Place Settings", "16 place settings", "16", 0.94, "valid", "attributes", "count"),
      attr(
        "Energy Certification",
        "energy star qualified",
        "ENERGY STAR",
        0.91,
        "valid",
        "attributes",
      ),
      attr("Tub Material", "s/s tub", "Stainless Steel", 0.88, "warning", "attributes"),
      attr(
        "Marketing Description",
        "—",
        "Quiet 44 dBA operation with a third rack…",
        0.93,
        "valid",
        "commerce",
      ),
      attr("Warranty", "1 yr limited", "12", 0.9, "valid", "commerce", "months"),
    ],
    evidence: [
      {
        field: "Voltage Rating",
        value: "120 V",
        source: "Manufacturer documentation",
        snippet: "Rated voltage: 120 volts, 60 Hz, 12 A service required.",
        confidence: 0.96,
        url: "#",
      },
      {
        field: "Sound Level",
        value: "44 dBA",
        source: "Product specification sheet (p. 2)",
        snippet: "Sound rating measured at 44 dBA under IEC 60704 conditions.",
        confidence: 0.94,
        url: "#",
      },
      {
        field: "Tub Material",
        value: "Stainless Steel",
        source: "Retail catalogue import",
        snippet: "S/S tub, PremiumDry condensation drying.",
        confidence: 0.79,
        url: "#",
      },
    ],
    assets: [
      { name: "shxm4ay55n_front.jpg", type: "Primary image", size: "1.8 MB" },
      { name: "shxm4ay55n_specsheet.pdf", type: "Spec sheet", size: "640 KB" },
      { name: "shxm4ay55n_install.pdf", type: "Installation guide", size: "1.2 MB" },
    ],
  },
  {
    id: "prd-84121",
    title: "2 in. 316 Stainless Steel Full Port Ball Valve, 1000 WOG, Threaded NPT",
    manufacturer: "Swagelok",
    brand: "Swagelok",
    mpn: "SS-65TF32",
    category: "Fluid Control / Ball Valves",
    unspsc: "40141607",
    attributeCount: 38,
    completeAttributes: 34,
    confidence: 0.89,
    status: "warning",
    updated: "2026-08-21T07:44:00Z",
    description:
      "Full port two-piece ball valve in 316 stainless steel with PTFE seats, rated 1000 WOG for industrial process lines.",
    attributes: [
      attr("Product Category", "ball valve", "Ball Valve", 0.98, "valid", "classification"),
      attr("Body Material", "SS316", "316 Stainless Steel", 0.95, "valid", "attributes"),
      attr("Port Size", '2"', "50.8", 0.97, "valid", "attributes", "mm"),
      attr("Pressure Rating", "1000 wog", "6895", 0.86, "warning", "attributes", "kPa"),
      attr("Seat Material", "ptfe", "PTFE", 0.93, "valid", "attributes"),
      attr("End Connection", "npt threaded", "NPT Threaded", 0.91, "valid", "attributes"),
      attr(
        "Temp Range",
        "-20F to 450F",
        "-28.9 – 232.2",
        0.74,
        "needs_review",
        "attributes",
        "°C",
        false,
      ),
      attr("Actuation", "manual lever", "Manual", 0.9, "valid", "attributes"),
      attr(
        "Marketing Description",
        "—",
        "Full port flow with low-torque PTFE seats…",
        0.88,
        "valid",
        "commerce",
      ),
    ],
    evidence: [
      {
        field: "Pressure Rating",
        value: "6895 kPa",
        source: "Manufacturer datasheet",
        snippet: "Working pressure 1000 psi WOG at 100 °F.",
        confidence: 0.86,
        url: "#",
      },
      {
        field: "Temp Range",
        value: "-28.9 – 232.2 °C",
        source: "Distributor listing",
        snippet: "Temperature range: -20F to 450F.",
        confidence: 0.74,
        url: "#",
      },
    ],
    assets: [
      { name: "ss-65tf32_render.png", type: "Primary image", size: "920 KB" },
      { name: "ss-65tf32_dimensional.pdf", type: "Drawing", size: "410 KB" },
    ],
  },
  {
    id: "prd-84122",
    title: "3 HP Three-Phase TEFC Industrial Motor, 1750 RPM, NEMA 182T Frame",
    manufacturer: "Baldor-Reliance",
    brand: "Baldor",
    mpn: "EM3661T",
    category: "Power Transmission / AC Motors",
    unspsc: "26101108",
    attributeCount: 45,
    completeAttributes: 39,
    confidence: 0.82,
    status: "needs_review",
    updated: "2026-08-20T18:20:00Z",
    description:
      "Totally enclosed fan-cooled three-phase induction motor with cast iron frame for continuous industrial duty.",
    attributes: [
      attr(
        "Product Category",
        "electric motor",
        "AC Induction Motor",
        0.97,
        "valid",
        "classification",
      ),
      attr("Power Rating", "3 hp", "2.24", 0.96, "valid", "attributes", "kW"),
      attr("Speed", "1750 rpm", "1750", 0.95, "valid", "attributes", "RPM"),
      attr("Voltage Rating", "230/460", "230/460", 0.81, "warning", "attributes", "V"),
      attr("Frame Size", "182T", "NEMA 182T", 0.93, "valid", "attributes"),
      attr("Enclosure", "tefc", "TEFC", 0.92, "valid", "attributes"),
      attr(
        "Efficiency Class",
        "prem eff",
        "IE3 Premium",
        0.68,
        "needs_review",
        "attributes",
        undefined,
        false,
      ),
      attr("Insulation Class", "class f", "F", 0.89, "valid", "attributes"),
      attr("Service Factor", "1.15", "1.15", 0.94, "valid", "attributes"),
      attr(
        "Marketing Description",
        "—",
        "Premium efficiency TEFC motor built for…",
        0.84,
        "valid",
        "commerce",
      ),
    ],
    evidence: [
      {
        field: "Efficiency Class",
        value: "IE3 Premium",
        source: "Legacy ERP export",
        snippet: "PREM EFF / NEMA Premium efficiency.",
        confidence: 0.68,
        url: "#",
      },
    ],
    assets: [{ name: "em3661t_photo.jpg", type: "Primary image", size: "1.1 MB" }],
  },
  {
    id: "prd-84123",
    title: "1-1/2 in. Carbon Steel 90° Long Radius Elbow, Schedule 40, Butt Weld",
    manufacturer: "Anvil International",
    brand: "Anvil",
    mpn: "ANV-LR90-150-S40",
    category: "Pipe Fittings / Elbows",
    unspsc: "40174803",
    attributeCount: 29,
    completeAttributes: 29,
    confidence: 0.95,
    status: "valid",
    updated: "2026-08-20T15:02:00Z",
    description:
      "ASME B16.9 long radius 90-degree butt weld elbow in A234 WPB carbon steel for schedule 40 piping systems.",
    attributes: [
      attr("Product Category", "pipe elbow", "Pipe Elbow", 0.99, "valid", "classification"),
      attr("Nominal Size", '1-1/2"', "40", 0.97, "valid", "attributes", "mm"),
      attr("Schedule", "sch 40", "Schedule 40", 0.98, "valid", "attributes"),
      attr("Material Grade", "a234 wpb", "ASTM A234 WPB", 0.96, "valid", "attributes"),
      attr("Angle", "90 deg", "90", 0.99, "valid", "attributes", "°"),
      attr("Standard", "asme b16.9", "ASME B16.9", 0.95, "valid", "attributes"),
      attr(
        "Marketing Description",
        "—",
        "Long radius elbow engineered for…",
        0.92,
        "valid",
        "commerce",
      ),
    ],
    evidence: [
      {
        field: "Material Grade",
        value: "ASTM A234 WPB",
        source: "Manufacturer documentation",
        snippet: "Material: ASTM A234 Grade WPB seamless.",
        confidence: 0.96,
        url: "#",
      },
    ],
    assets: [{ name: "anv_lr90_drawing.pdf", type: "Drawing", size: "260 KB" }],
  },
  {
    id: "prd-84124",
    title: "End Suction Centrifugal Pump, 5 HP, 2 in. Discharge, Cast Iron",
    manufacturer: "Grundfos",
    brand: "Grundfos",
    mpn: "NK-50-200/219",
    category: "Pumps / Centrifugal Pumps",
    unspsc: "40151504",
    attributeCount: 47,
    completeAttributes: 33,
    confidence: 0.63,
    status: "invalid",
    updated: "2026-08-20T11:37:00Z",
    description:
      "Single-stage end suction centrifugal pump for water transfer and HVAC circulation duty.",
    attributes: [
      attr("Product Category", "pump", "Centrifugal Pump", 0.94, "valid", "classification"),
      attr("Power Rating", "5hp", "3.73", 0.9, "valid", "attributes", "kW"),
      attr("Discharge Size", '2"', "50.8", 0.92, "valid", "attributes", "mm"),
      attr("Max Flow", "220 gpm", "13.9", 0.71, "needs_review", "attributes", "L/s", false),
      attr("Max Head", "—", "", 0.0, "invalid", "attributes", "m", false),
      attr(
        "Impeller Material",
        "bronze?",
        "Bronze",
        0.52,
        "invalid",
        "attributes",
        undefined,
        false,
      ),
      attr("Seal Type", "mech seal", "Mechanical Seal", 0.86, "valid", "attributes"),
      attr("Marketing Description", "—", "", 0.0, "invalid", "commerce", undefined, false),
    ],
    evidence: [
      {
        field: "Impeller Material",
        value: "Bronze",
        source: "Unverified supplier feed",
        snippet: "impeller: bronze? (field ambiguous in source row)",
        confidence: 0.52,
        url: "#",
      },
    ],
    assets: [],
  },
  {
    id: "prd-84125",
    title: "Undercounter Commercial Glasswasher, 30 Racks/Hr, 208-240V",
    manufacturer: "Hobart",
    brand: "Hobart",
    mpn: "LXGEPR-2",
    category: "Commercial Kitchen / Dishwashers",
    unspsc: "52141505",
    attributeCount: 40,
    completeAttributes: 37,
    confidence: 0.91,
    status: "valid",
    updated: "2026-08-19T16:05:00Z",
    description:
      "High-temperature undercounter glasswasher with built-in booster heater for foodservice environments.",
    attributes: [
      attr(
        "Product Category",
        "glasswasher",
        "Commercial Dishwasher",
        0.96,
        "valid",
        "classification",
      ),
      attr("Voltage Rating", "208-240v", "208–240", 0.93, "valid", "attributes", "V"),
      attr("Throughput", "30 racks/hr", "30", 0.94, "valid", "attributes", "racks/h"),
      attr("Water Consumption", "0.74 gal/rack", "2.8", 0.89, "valid", "attributes", "L/rack"),
      attr("Booster Heater", "built-in", "Integrated", 0.9, "valid", "attributes"),
      attr(
        "Marketing Description",
        "—",
        "High-temp sanitizing in an undercounter…",
        0.87,
        "valid",
        "commerce",
      ),
    ],
    evidence: [
      {
        field: "Water Consumption",
        value: "2.8 L/rack",
        source: "Manufacturer documentation",
        snippet: "0.74 gallons per rack final rinse consumption.",
        confidence: 0.89,
        url: "#",
      },
    ],
    assets: [{ name: "lxgepr2_front.jpg", type: "Primary image", size: "1.4 MB" }],
  },
];

export const dashboardMetrics = [
  {
    label: "Products Processed",
    value: "128,470",
    change: "+12.4%",
    trend: "up" as const,
    hint: "Across 34 supplier catalogues this quarter",
    accent: "primary" as const,
  },
  {
    label: "Commerce Ready",
    value: "91.3%",
    change: "+3.1%",
    trend: "up" as const,
    hint: "Passing all required-field and LOV checks",
    accent: "success" as const,
  },
  {
    label: "Needs Review",
    value: "4,812",
    change: "-8.7%",
    trend: "down" as const,
    hint: "Low-confidence attributes queued for humans",
    accent: "warning" as const,
  },
  {
    label: "LOV Compliance",
    value: "98.6%",
    change: "+0.9%",
    trend: "up" as const,
    hint: "Normalized values inside allowed vocabularies",
    accent: "cyan" as const,
  },
];

export const volumeSeries = [
  { day: "Mon", processed: 14200, enriched: 12800 },
  { day: "Tue", processed: 17400, enriched: 15900 },
  { day: "Wed", processed: 16100, enriched: 14700 },
  { day: "Thu", processed: 20800, enriched: 19200 },
  { day: "Fri", processed: 23600, enriched: 22100 },
  { day: "Sat", processed: 12100, enriched: 11400 },
  { day: "Sun", processed: 9800, enriched: 9300 },
];

export const validationSplit = [
  { name: "Valid", value: 71.4, key: "valid" },
  { name: "Warning", value: 17.2, key: "warning" },
  { name: "Needs Review", value: 8.1, key: "needs_review" },
  { name: "Invalid", value: 3.3, key: "invalid" },
];

export const completenessSeries = [
  { field: "Identity", value: 99.2 },
  { field: "Classification", value: 97.4 },
  { field: "Technical", value: 92.8 },
  { field: "Commerce", value: 88.1 },
  { field: "Media", value: 79.6 },
];

export const complianceSeries = [
  { week: "W31", lov: 94.1, uom: 91.8 },
  { week: "W32", lov: 95.3, uom: 93.2 },
  { week: "W33", lov: 96.4, uom: 94.6 },
  { week: "W34", lov: 97.2, uom: 96.1 },
  { week: "W35", lov: 98.1, uom: 97.0 },
  { week: "W36", lov: 98.6, uom: 97.8 },
];

export const enrichmentJobs = [
  {
    id: "job-4821",
    file: "grainger_valves_q3.csv",
    rows: 12480,
    status: "completed" as const,
    ready: "98.2%",
    duration: "6m 12s",
    started: "12 min ago",
  },
  {
    id: "job-4820",
    file: "bosch_appliances_master.xlsx",
    rows: 3240,
    status: "running" as const,
    ready: "62.5%",
    duration: "3m 44s",
    started: "24 min ago",
  },
  {
    id: "job-4819",
    file: "anvil_fittings_full.csv",
    rows: 28610,
    status: "completed" as const,
    ready: "96.7%",
    duration: "14m 02s",
    started: "1 hr ago",
  },
  {
    id: "job-4818",
    file: "legacy_pumps_export.csv",
    rows: 1890,
    status: "failed" as const,
    ready: "—",
    duration: "0m 51s",
    started: "2 hrs ago",
  },
  {
    id: "job-4817",
    file: "baldor_motors_2026.xlsx",
    rows: 7420,
    status: "completed" as const,
    ready: "94.1%",
    duration: "8m 30s",
    started: "4 hrs ago",
  },
];

export interface ReviewItem {
  id: string;
  product: string;
  mpn: string;
  field: string;
  aiValue: string;
  expected: string;
  confidence: number;
  reason: string;
  evidence: string;
  severity: ValidationStatus;
}

export const reviewQueue: ReviewItem[] = [
  {
    id: "rev-2201",
    product: "End Suction Centrifugal Pump, 5 HP",
    mpn: "NK-50-200/219",
    field: "Impeller Material",
    aiValue: "Bronze",
    expected: "Cast Iron | Bronze | Stainless Steel | Duplex",
    confidence: 0.52,
    reason: "Source value ambiguous — extracted token contained an uncertainty marker",
    evidence: '"impeller: bronze?" — unverified supplier feed',
    severity: "invalid",
  },
  {
    id: "rev-2202",
    product: "3 HP Three-Phase TEFC Industrial Motor",
    mpn: "EM3661T",
    field: "Efficiency Class",
    aiValue: "IE3 Premium",
    expected: "IE1 | IE2 | IE3 | IE4",
    confidence: 0.68,
    reason: "Abbreviation mapped to LOV member below the 0.80 auto-accept threshold",
    evidence: '"PREM EFF / NEMA Premium efficiency" — legacy ERP export',
    severity: "needs_review",
  },
  {
    id: "rev-2203",
    product: "2 in. 316 Stainless Steel Ball Valve",
    mpn: "SS-65TF32",
    field: "Temp Range",
    aiValue: "-28.9 – 232.2 °C",
    expected: "Range in °C with both bounds populated",
    confidence: 0.74,
    reason: "Unit conversion from °F produced non-canonical precision",
    evidence: '"Temperature range: -20F to 450F" — distributor listing',
    severity: "needs_review",
  },
  {
    id: "rev-2204",
    product: "24 in. Built-In Dishwasher, 44 dBA",
    mpn: "SHXM4AY55N",
    field: "Tub Material",
    aiValue: "Stainless Steel",
    expected: "Stainless Steel | Polypropylene | Hybrid",
    confidence: 0.79,
    reason: "Abbreviated source token 's/s' resolved with medium confidence",
    evidence: '"S/S tub, PremiumDry condensation drying." — retail catalogue',
    severity: "warning",
  },
  {
    id: "rev-2205",
    product: "End Suction Centrifugal Pump, 5 HP",
    mpn: "NK-50-200/219",
    field: "Max Head",
    aiValue: "—",
    expected: "Required numeric value with UOM (m)",
    confidence: 0,
    reason: "Required field missing from every ingested source",
    evidence: "No supporting evidence found across 3 sources",
    severity: "invalid",
  },
];

export const evaluationMetrics = [
  { label: "Required Field Completion", value: 96.4, target: 95, delta: "+1.8" },
  { label: "Attribute Normalization", value: 94.1, target: 92, delta: "+2.4" },
  { label: "LOV Compliance", value: 98.6, target: 98, delta: "+0.9" },
  { label: "UOM Compliance", value: 97.8, target: 97, delta: "+1.2" },
  { label: "Validation Rate", value: 91.3, target: 90, delta: "+0.6" },
  { label: "Human Review Rate", value: 6.7, target: 10, delta: "-2.1", lowerIsBetter: true },
];

export const accuracySeries = [
  { run: "v0.6", precision: 88.2, recall: 84.9, f1: 86.5 },
  { run: "v0.7", precision: 90.4, recall: 87.6, f1: 89.0 },
  { run: "v0.8", precision: 92.7, recall: 90.1, f1: 91.4 },
  { run: "v0.9", precision: 94.3, recall: 92.4, f1: 93.3 },
  { run: "v1.0", precision: 96.1, recall: 94.2, f1: 95.1 },
];

export const latencySeries = [
  { stage: "Ingest", p50: 40, p95: 96 },
  { stage: "Extract", p50: 310, p95: 720 },
  { stage: "Normalize", p50: 120, p95: 260 },
  { stage: "Validate", p50: 85, p95: 190 },
  { stage: "Enrich", p50: 240, p95: 610 },
];

export const fieldBreakdown = [
  { field: "Voltage Rating", checks: 12480, pass: 99.1, review: 0.6, fail: 0.3 },
  { field: "Pressure Rating", checks: 9840, pass: 96.2, review: 2.9, fail: 0.9 },
  { field: "Material Grade", checks: 14220, pass: 97.8, review: 1.7, fail: 0.5 },
  { field: "Dimensions", checks: 21640, pass: 98.4, review: 1.2, fail: 0.4 },
  { field: "Efficiency Class", checks: 4310, pass: 88.6, review: 9.1, fail: 2.3 },
  { field: "Marketing Description", checks: 18900, pass: 92.4, review: 5.8, fail: 1.8 },
];

export const evaluationDataset = [
  { label: "Products evaluated", value: "24,860" },
  { label: "Fields evaluated", value: "1,043,120" },
  { label: "Validation checks performed", value: "3,876,455" },
];

// Stages shown on the Ingestion page. Each one matches a real step in
// backend/app/services/pipeline.py — keep them in sync.
export const pipelineStages = [
  { key: "INGEST", detail: "Validate type & size, parse CSV/XLSX rows" },
  { key: "MAP", detail: "Deterministic header → field mapping" },
  { key: "EXTRACT", detail: "Gemini structured JSON, schema-validated" },
  { key: "VALIDATE", detail: "Required-field checks & confidence score" },
  { key: "STORE", detail: "Persist products to MongoDB" },
  { key: "DELIVER", detail: "Build the delivery-format CSV" },
];
