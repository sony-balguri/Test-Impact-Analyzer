import React, { useState } from 'react'
import Sidebar from './components/Sidebar'
import Header from './components/Header'
import ImpactAnalyzer from './pages/ImpactAnalyzer'

export default function App() {
  const [activeTab, setActiveTab] = useState('impact-analyzer')

  return (
    <div className="flex h-screen bg-[#eef1f6]">
      <Sidebar activeTab={activeTab} setActiveTab={setActiveTab} />
      <div className="flex-1 flex flex-col overflow-hidden">
        <Header activeTab={activeTab} />
        <main className="flex-1 overflow-auto p-5">
          {activeTab === 'impact-analyzer' && <ImpactAnalyzer />}
        </main>
      </div>
    </div>
  )
}
