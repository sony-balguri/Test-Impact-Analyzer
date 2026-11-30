import React from 'react'

export default function MetricCard({ label, value, sub, tone = 'text-slate-800' }) {
  return (
    <div className="panel-card px-4 py-3">
      <div className="text-xs font-medium text-gray-500">{label}</div>
      <div className={`text-2xl font-bold ${tone}`}>{value}</div>
      {sub && <div className="text-xs text-gray-400 mt-0.5">{sub}</div>}
    </div>
  )
}
