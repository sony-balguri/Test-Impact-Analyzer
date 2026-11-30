import React from 'react'
import { FiActivity, FiSettings, FiHelpCircle } from 'react-icons/fi'
import { RiRobot2Line } from 'react-icons/ri'

const navItems = [{ id: 'impact-analyzer', label: 'Test Impact Analyzer', icon: FiActivity }]

export default function Sidebar({ activeTab, setActiveTab }) {
  return (
    <aside className="w-16 bg-[#2c3e6b] flex flex-col items-center py-4 gap-1">
      <div className="w-10 h-10 bg-white rounded-xl flex items-center justify-center mb-6 shadow-md">
        <RiRobot2Line className="text-[#4a6fa5] text-xl" />
      </div>
      {navItems.map(({ id, label, icon: Icon }) => (
        <button
          key={id}
          onClick={() => setActiveTab(id)}
          title={label}
          className={`w-11 h-11 rounded-xl flex items-center justify-center transition-all ${
            activeTab === id ? 'bg-white/20 text-white' : 'text-white/50 hover:text-white hover:bg-white/10'
          }`}
        >
          <Icon className="text-lg" />
        </button>
      ))}
      <div className="flex-1" />
      <button className="w-11 h-11 rounded-xl flex items-center justify-center text-white/50 hover:text-white hover:bg-white/10" title="Settings">
        <FiSettings className="text-lg" />
      </button>
      <button className="w-11 h-11 rounded-xl flex items-center justify-center text-white/50 hover:text-white hover:bg-white/10" title="Help">
        <FiHelpCircle className="text-lg" />
      </button>
    </aside>
  )
}
