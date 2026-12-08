import { useEffect, useState, type ReactNode } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip as RTooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  volumeSeries,
  validationSplit,
  completenessSeries,
  complianceSeries,
  accuracySeries,
  latencySeries,
} from "@/data/mock";

function useMounted() {
  const [m, setM] = useState(false);
  useEffect(() => setM(true), []);
  return m;
}

export function ChartFrame({
  title,
  subtitle,
  action,
  children,
  height = 260,
}: {
  title: string;
  subtitle: string;
  action?: ReactNode;
  children: ReactNode;
  height?: number;
}) {
  const mounted = useMounted();
  return (
    <section className="panel p-5 transition-colors duration-300 hover:border-primary/25">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold">{title}</h3>
          <p className="mt-1 text-xs text-muted-foreground">{subtitle}</p>
        </div>
        {action}
      </div>
      <div style={{ height }}>
        {mounted ? (
          <ResponsiveContainer width="100%" height="100%">
            {children as never}
          </ResponsiveContainer>
        ) : (
          <div className="h-full w-full rounded-lg shimmer" />
        )}
      </div>
    </section>
  );
}

const axis = {
  stroke: "var(--muted-foreground)",
  fontSize: 11,
  tickLine: false,
  axisLine: false,
};

const tooltipStyle = {
  contentStyle: {
    background: "var(--popover)",
    border: "1px solid var(--hairline)",
    borderRadius: 10,
    fontSize: 12,
    boxShadow: "var(--shadow-elevated)",
    color: "var(--popover-foreground)",
  },
  labelStyle: { color: "var(--muted-foreground)", fontSize: 11 },
  cursor: { fill: "color-mix(in oklab, var(--primary) 8%, transparent)" },
};

export function VolumeChart() {
  return (
    <AreaChart data={volumeSeries} margin={{ left: -18, right: 6, top: 6 }}>
      <defs>
        <linearGradient id="gProcessed" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="var(--primary)" stopOpacity={0.45} />
          <stop offset="100%" stopColor="var(--primary)" stopOpacity={0} />
        </linearGradient>
        <linearGradient id="gEnriched" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="var(--cyan)" stopOpacity={0.3} />
          <stop offset="100%" stopColor="var(--cyan)" stopOpacity={0} />
        </linearGradient>
      </defs>
      <CartesianGrid strokeDasharray="3 3" stroke="var(--hairline)" vertical={false} />
      <XAxis dataKey="day" {...axis} />
      <YAxis {...axis} width={54} />
      <RTooltip {...tooltipStyle} />
      <Area
        type="monotone"
        dataKey="processed"
        stroke="var(--primary)"
        strokeWidth={2}
        fill="url(#gProcessed)"
      />
      <Area
        type="monotone"
        dataKey="enriched"
        stroke="var(--cyan)"
        strokeWidth={2}
        fill="url(#gEnriched)"
      />
    </AreaChart>
  );
}

const splitColors: Record<string, string> = {
  valid: "var(--success)",
  warning: "var(--warning)",
  needs_review: "var(--info)",
  invalid: "var(--danger)",
};

export function ValidationChart() {
  return (
    <PieChart>
      <RTooltip {...tooltipStyle} cursor={false} />
      <Pie
        data={validationSplit}
        dataKey="value"
        nameKey="name"
        innerRadius="62%"
        outerRadius="88%"
        paddingAngle={3}
        stroke="none"
      >
        {validationSplit.map((d) => (
          <Cell key={d.key} fill={splitColors[d.key]} />
        ))}
      </Pie>
    </PieChart>
  );
}

export function CompletenessChart() {
  return (
    <BarChart data={completenessSeries} layout="vertical" margin={{ left: 24, right: 12 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="var(--hairline)" horizontal={false} />
      <XAxis type="number" domain={[60, 100]} {...axis} />
      <YAxis type="category" dataKey="field" width={92} {...axis} />
      <RTooltip {...tooltipStyle} />
      <Bar dataKey="value" fill="var(--violet)" radius={[0, 5, 5, 0]} barSize={16} />
    </BarChart>
  );
}

export function ComplianceChart() {
  return (
    <LineChart data={complianceSeries} margin={{ left: -18, right: 6, top: 6 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="var(--hairline)" vertical={false} />
      <XAxis dataKey="week" {...axis} />
      <YAxis domain={[88, 100]} {...axis} width={44} />
      <RTooltip {...tooltipStyle} cursor={false} />
      <Line type="monotone" dataKey="lov" stroke="var(--primary)" strokeWidth={2} dot={false} />
      <Line
        type="monotone"
        dataKey="uom"
        stroke="var(--cyan)"
        strokeWidth={2}
        dot={false}
        strokeDasharray="4 3"
      />
    </LineChart>
  );
}

export function AccuracyChart() {
  return (
    <LineChart data={accuracySeries} margin={{ left: -18, right: 6, top: 6 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="var(--hairline)" vertical={false} />
      <XAxis dataKey="run" {...axis} />
      <YAxis domain={[80, 100]} {...axis} width={44} />
      <RTooltip {...tooltipStyle} cursor={false} />
      <Line
        type="monotone"
        dataKey="precision"
        stroke="var(--primary)"
        strokeWidth={2}
        dot={{ r: 2 }}
      />
      <Line
        type="monotone"
        dataKey="recall"
        stroke="var(--violet)"
        strokeWidth={2}
        dot={{ r: 2 }}
      />
      <Line type="monotone" dataKey="f1" stroke="var(--cyan)" strokeWidth={2} dot={{ r: 2 }} />
    </LineChart>
  );
}

export function LatencyChart() {
  return (
    <BarChart data={latencySeries} margin={{ left: -18, right: 6, top: 6 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="var(--hairline)" vertical={false} />
      <XAxis dataKey="stage" {...axis} />
      <YAxis {...axis} width={44} />
      <RTooltip {...tooltipStyle} />
      <Bar dataKey="p50" fill="var(--primary)" radius={[5, 5, 0, 0]} barSize={16} />
      <Bar dataKey="p95" fill="var(--violet)" radius={[5, 5, 0, 0]} barSize={16} />
    </BarChart>
  );
}

export function Legend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      {items.map((i) => (
        <span
          key={i.label}
          className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.1em] text-muted-foreground"
        >
          <span className="h-2 w-2 rounded-full" style={{ background: i.color }} />
          {i.label}
        </span>
      ))}
    </div>
  );
}
