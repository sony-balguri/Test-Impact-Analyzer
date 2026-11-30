import React from 'react'
import { RiRobot2Line } from 'react-icons/ri'

const titles = { 'impact-analyzer': 'AI Test Impact Analyzer' }

export default function Header({ activeTab }) {
  return (
    <header className="bg-gradient-to-r from-[#3b5998] to-[#5b8dc9] px-6 py-3 flex items-center gap-3 shadow-md">
      <div className="w-9 h-9 bg-white rounded-full flex items-center justify-center shadow">
        <RiRobot2Line className="text-[#4a6fa5] text-lg" />
      </div>
      <h1 className="text-white text-lg font-semibold tracking-wide">{titles[activeTab] || 'Test Impact Analyzer'}</h1>
    </header>
  )
}
