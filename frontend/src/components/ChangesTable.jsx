import React from 'react'

const typeBadge = (t) =>
  t === 'ADDED' ? 'badge-added'
  : t === 'REMOVED' ? 'badge-removed'
  : t === 'REORDERED' || t === 'SECTION_CHANGED' || t === 'POSITION_SHIFTED' ? 'badge-moved'
  : 'badge-modified'

const sevBadge = (s) => (s === 'High' ? 'badge-high' : s === 'Medium' ? 'badge-medium' : 'badge-low')

export default function ChangesTable({ changes = [] }) {
  if (!changes.length) return <p className="text-sm text-gray-500 p-4">No DOM changes detected.</p>
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="bg-gray-50 text-gray-600 text-xs uppercase">
          <tr>
            <th className="px-3 py-2 text-left">ID</th>
            <th className="px-3 py-2 text-left">Change</th>
            <th className="px-3 py-2 text-left">Element</th>
            <th className="px-3 py-2 text-left">Section</th>
            <th className="px-3 py-2 text-left">Severity</th>
            <th className="px-3 py-2 text-left">Details</th>
          </tr>
        </thead>
        <tbody>
          {changes.map((c) => (
            <tr key={c.change_id} className="border-t border-gray-100 align-top">
              <td className="px-3 py-2 font-mono text-xs">{c.change_id}</td>
              <td className="px-3 py-2">
                <div className="flex flex-wrap gap-1">
                  {c.change_types.map((t) => <span key={t} className={typeBadge(t)}>{t.replace('_', ' ')}</span>)}
                </div>
              </td>
              <td className="px-3 py-2 font-mono text-xs">{c.element}</td>
              <td className="px-3 py-2 text-xs text-gray-600">{c.container}</td>
              <td className="px-3 py-2"><span className={sevBadge(c.severity)}>{c.severity}</span></td>
              <td className="px-3 py-2 text-xs text-gray-700">
                {c.details_text.map((d, i) => <div key={i}>{d}</div>)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
