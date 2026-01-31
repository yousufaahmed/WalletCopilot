import { Link, Navigate, Route, Routes } from 'react-router-dom'
import './App.css'
import Home from './pages/Home.jsx'
import TokenChecks from './pages/TokenChecks.jsx'

function App() {
  return (
    <div className="app">
      <header className="app-header">
        <div className="header-top">
          <div>
            <h1>WalletCopilot</h1>
            <p>FastAPI + React + Phantom Wallet</p>
          </div>
          <nav className="nav">
            <Link className="nav-link" to="/">Wallet</Link>
            <Link className="nav-link" to="/checks">Token Checks</Link>
          </nav>
        </div>
      </header>

      <main className="app-main">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/checks" element={<TokenChecks />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  )
}

export default App
