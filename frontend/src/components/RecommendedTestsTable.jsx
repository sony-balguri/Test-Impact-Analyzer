import React from 'react'

const sevBadge = (s) => (s === 'High' ? 'badge-high' : s === 'Medium' ? 'badge-medium' : 'badge-low')

export default function RecommendedTestsTable({ tests = [], expected = [] }) {
  if (!tests.length) return <p className="text-sm text-gray-500 p-4">No tests need to be executed.</p>
  const exp = new Set(expected.map((e) => e.toUpperCase()))
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="bg-gray-50 text-gray-600 text-xs uppercase">
          <tr>
            <th className="px-3 py-2 text-left">Test ID</th>
            <th className="px-3 py-2 text-left">Title</th>
            <th className="px-3 py-2 text-left">Priority</th>
            <th className="px-3 py-2 text-left">Impact</th>
            <th className="px-3 py-2 text-left">Score</th>
            <th className="px-3 py-2 text-left">Source</th>
            <th className="px-3 py-2 text-left">Changes</th>
            <th className="px-3 py-2 text-left">Reason</th>
          </tr>
        </thead>
        <tbody>
          {tests.map((t) => (
            <tr key={t.test_id} className="border-t border-gray-100 align-top">
              <td className="px-3 py-2 font-mono text-xs whitespace-nowrap">
                {t.test_id}
                {exp.size > 0 && (exp.has(t.test_id.toUpperCase())
                  ? <span className="ml-1 text-green-600" title="Expected">✓</span>
                  : <span className="ml-1 text-red-500" title="Not expected">✗</span>)}
              </td>
              <td className="px-3 py-2">{t.title}</td>
              <td className="px-3 py-2"><span className={sevBadge(t.priority)}>{t.priority}</span></td>
              <td className="px-3 py-2 text-xs">{t.impact_type}</td>
              <td className="px-3 py-2 text-xs">{t.rule_score}</td>
              <td className="px-3 py-2 text-xs whitespace-nowrap">{t.source}</td>
              <td className="px-3 py-2 font-mono text-xs">{t.change_ids.join(', ')}</td>
              <td className="px-3 py-2 text-xs text-gray-700">{t.reason}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
