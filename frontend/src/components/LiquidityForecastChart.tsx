"use client";

import { useState } from "react";
import {
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  BarChart,
  Bar,
  Cell,
} from "recharts";
import type { LiquidityForecast } from "@/lib/api";

interface LiquidityForecastChartProps {
  data: LiquidityForecast[];
}

const formatINR = (value: number) => {
  if (value >= 100000) return `₹${(value / 100000).toFixed(1)}L`;
  if (value >= 1000) return `₹${(value / 1000).toFixed(1)}K`;
  return `₹${value}`;
};

export default function LiquidityForecastChart({ data }: LiquidityForecastChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  const chartData = data.map((item) => ({
    name: item.panchayat_name.length > 12
      ? item.panchayat_name.slice(0, 12) + "…"
      : item.panchayat_name,
    fullName: item.panchayat_name,
    "Current Float": item.current_float,
    "P50 Demand": item.p50_demand,
    "P90 Demand": item.p90_demand,
    shortfall: item.shortfall_p90,
    alertLevel: item.alert_level,
    bcId: item.bc_id,
  }));

  return (
    <div className="w-full">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-800">
            72-Hour DBT Cash Demand Forecast
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Current BC float vs projected P50/P90 demand per panchayat
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <span className="flex items-center gap-1">
            <span className="w-3 h-3 rounded-sm bg-indigo-500" />
            Current Float
          </span>
          <span className="flex items-center gap-1">
            <span className="w-3 h-3 rounded-sm bg-amber-400" />
            P50 Demand
          </span>
          <span className="flex items-center gap-1">
            <span className="w-3 h-3 rounded-sm bg-red-500" />
            P90 Demand
          </span>
        </div>
      </div>

      <ResponsiveContainer width="100%" height={380}>
        <BarChart
          data={chartData}
          margin={{ top: 10, right: 10, left: 10, bottom: 30 }}
          onMouseMove={(state) => {
            if (state?.activeTooltipIndex !== undefined) {
              setHoveredIdx(Number(state.activeTooltipIndex));
            }
          }}
          onMouseLeave={() => setHoveredIdx(null)}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis
            dataKey="name"
            tick={{ fontSize: 11, fill: "#64748b" }}
            angle={-30}
            textAnchor="end"
            height={60}
          />
          <YAxis
            tickFormatter={formatINR}
            tick={{ fontSize: 11, fill: "#64748b" }}
            width={70}
          />
          <Tooltip
            formatter={(value, name) => [formatINR(Number(value ?? 0)), String(name)]}
            labelFormatter={(label, payload) => {
              const full = payload?.[0]?.payload?.fullName;
              return full || label;
            }}
            contentStyle={{
              backgroundColor: "#ffffff",
              border: "1px solid #e2e8f0",
              borderRadius: "8px",
              fontSize: "12px",
            }}
          />
          <Legend wrapperStyle={{ display: "none" }} />
          <Bar dataKey="Current Float" radius={[4, 4, 0, 0]} maxBarSize={30}>
            {chartData.map((entry, index) => (
              <Cell
                key={`float-${index}`}
                fill={entry.shortfall > 0 ? "#818cf8" : "#6366f1"}
                opacity={hoveredIdx !== null && hoveredIdx !== index ? 0.4 : 1}
              />
            ))}
          </Bar>
          <Bar dataKey="P50 Demand" radius={[4, 4, 0, 0]} maxBarSize={30}>
            {chartData.map((entry, index) => (
              <Cell
                key={`p50-${index}`}
                fill="#fbbf24"
                opacity={hoveredIdx !== null && hoveredIdx !== index ? 0.4 : 1}
              />
            ))}
          </Bar>
          <Bar dataKey="P90 Demand" radius={[4, 4, 0, 0]} maxBarSize={30}>
            {chartData.map((entry, index) => (
              <Cell
                key={`p90-${index}`}
                fill={entry.shortfall > 0 ? "#dc2626" : "#ef4444"}
                opacity={hoveredIdx !== null && hoveredIdx !== index ? 0.4 : 1}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>

      {/* Shortfall summary */}
      {data.filter((d) => d.shortfall_p90 > 0).length > 0 && (
        <div className="mt-3 p-3 rounded-lg bg-red-50 border border-red-200">
          <p className="text-xs font-semibold text-red-700">
            ⚠ {data.filter((d) => d.shortfall_p90 > 0).length} panchayat(s) with projected P90 shortfall
          </p>
          <div className="mt-1 flex flex-wrap gap-2">
            {data
              .filter((d) => d.shortfall_p90 > 0)
              .map((d) => (
                <span
                  key={d.bc_id}
                  className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-red-100 text-red-800"
                >
                  {d.panchayat_name}: {formatINR(d.shortfall_p90)}
                </span>
              ))}
          </div>
        </div>
      )}
    </div>
  );
}
