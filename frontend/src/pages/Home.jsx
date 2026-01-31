import axios from 'axios'
import { useEffect, useState } from 'react'
import { useWallet } from '../contexts/WalletContext.jsx'

// Use Vite proxy (see `vite.config.js`) so frontend can call backend at `/api/*`
const API_BASE_URL = ''

export default function Home() {
  const {
    solanaCluster,
    rpcUrl,
    setRpcUrl,
    walletStatus,
    publicKey,
    shortKey,
    connectPhantom,
    disconnectPhantom,
    refreshWalletData,
    solBalance,
    solLoading,
    solError,
    tokens,
    tokenLoading,
    tokenError,
    txs,
    txLoading,
    txError,
  } = useWallet()

  const [message, setMessage] = useState('')
  const [health, setHealth] = useState(null)
  const [loading, setLoading] = useState(false)

  // New: news & chat states
  const [newsItems, setNewsItems] = useState([])
  const [newsLoading, setNewsLoading] = useState(false)
  const [newsError, setNewsError] = useState('')

  const [chatMessages, setChatMessages] = useState([])
  const [chatInput, setChatInput] = useState('')
  const [chatLoading, setChatLoading] = useState(false)

  // Token metadata (prices, etc.)
  const [tokenMetadata, setTokenMetadata] = useState({})
  const [tokenPrices, setTokenPrices] = useState({})

  // SOL price (from Jupiter) — only available on mainnet
  const [solPrice, setSolPrice] = useState(null)
  const SOL_MINT = 'So11111111111111111111111111111111111111112'

  useEffect(() => {
    fetchHealth()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    // Fetch metadata for tokens when we have a public key and tokens list
    if (!publicKey || tokens.length === 0) return
    const fetchMetadata = async () => {
      try {
        const pairs = await Promise.all(
          tokens.map(async (t) => {
            try {
              let resp = await fetch(`/api/token/metadata?mint=${t.mint}&cluster=${solanaCluster}`)
              // If not found on the selected cluster, retry devnet (for devnet-only mints like devnet USDC)
              if (resp && resp.status === 404 && solanaCluster !== 'devnet') {
                console.debug('Token metadata not found on selected cluster, retrying on devnet for', t.mint)
                resp = await fetch(`/api/token/metadata?mint=${t.mint}&cluster=devnet`)
              }
              if (!resp.ok) return [t.mint, null]
              const data = await resp.json()
              return [t.mint, data]
            } catch (e) {
              return [t.mint, null]
            }
          })
        )
        setTokenMetadata(Object.fromEntries(pairs))
      } catch (e) {
        console.error('Error fetching token metadata', e)
      }
    }
    fetchMetadata()
  }, [publicKey, tokens, solanaCluster])

  // Fetch SOL price — use the single `/api/price` endpoint for SOL
  useEffect(() => {
    const fetchSolPrice = async () => {
      try {
        const resp = await fetch(`/api/price?ids=${SOL_MINT}`)
        if (!resp.ok) return
        const data = await resp.json()
        const p = data[SOL_MINT] && data[SOL_MINT].price ? data[SOL_MINT].price : null
        setSolPrice(p)
      } catch (e) {
        console.error('Error fetching SOL price', e)
      }
    }

    fetchSolPrice()
  }, [solanaCluster])

  // Batch fetch prices for SPL tokens to ensure tokens like USDC show prices
  useEffect(() => {
    if (!publicKey || tokens.length === 0) {
      setTokenPrices({})
      return
    }
    const ids = tokens.map((t) => t.mint).filter(Boolean).join(',')
    if (!ids) {
      setTokenPrices({})
      return
    }

    const fetchPrices = async () => {
      try {
        const resp = await fetch(`/api/price?ids=${encodeURIComponent(ids)}`)
        if (!resp.ok) return
        const data = await resp.json()
        // Normalize keys to be both original and lowercased to handle case differences
        const normalized = {}
        Object.keys(data || {}).forEach((k) => {
          const v = data[k]
          normalized[k] = v
          normalized[k.toLowerCase()] = v
        })
        console.debug('Fetched token prices', { ids, raw: data, normalizedKeys: Object.keys(normalized) })
        setTokenPrices(normalized)
      } catch (e) {
        console.error('Error fetching token prices', e)
      }
    }

    fetchPrices()
  }, [publicKey, tokens, solanaCluster])

  const fetchHealth = async () => {
    try {
      const response = await axios.get(`${API_BASE_URL}/api/health`)
      setHealth(response.data)
    } catch (error) {
      console.error('Error fetching health:', error)
      setHealth({ status: 'error', message: 'Failed to connect to API' })
    }
  }

  const fetchNews = async () => {
    setNewsLoading(true)
    setNewsError('')
    try {
      const mints = tokens.map((t) => t.mint).filter(Boolean)
      if (mints.length === 0) {
        setNewsItems([])
        return
      }
      const resp = await fetch(`/api/news`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mints, cluster: solanaCluster }),
      })
      if (resp.ok) {
        const data = await resp.json()
        setNewsItems(data)
      } else {
        setNewsError('Failed to fetch recent news from server')
      }
    } catch (e) {
      console.error('Error fetching news', e)
      setNewsError('Failed to fetch recent news')
    } finally {
      setNewsLoading(false)
    }
  }

  const fetchHello = async () => {
    setLoading(true)
    try {
      const response = await axios.get(`${API_BASE_URL}/api/hello`)
      setMessage(response.data.message)
    } catch (error) {
      console.error('Error fetching hello:', error)
      setMessage('Failed to connect to API')
    } finally {
      setLoading(false)
    }
  }

  const sendChatMessage = async (text) => {
    const trimmed = String(text || '').trim()
    if (!trimmed) return
    const msg = { id: Date.now(), speaker: 'user', text: trimmed, ts: new Date().toISOString() }
    setChatMessages((c) => [...c, msg])
    setChatInput('')
    setChatLoading(true)

    try {
      const payload = {
        message: trimmed,
        context: { publicKey, tokens, cluster: solanaCluster },
      }
      const resp = await fetch(`/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (resp.ok) {
        const data = await resp.json()
        if (data.available && data.result) {
          const botText = JSON.stringify(data.result)
          const botMsg = { id: Date.now() + 1, speaker: 'bot', text: botText, ts: new Date().toISOString() }
          setChatMessages((c) => [...c, botMsg])
        } else {
          const botMsg = { id: Date.now() + 1, speaker: 'bot', text: data.message || 'Chat service unavailable', ts: new Date().toISOString() }
          setChatMessages((c) => [...c, botMsg])
        }
      } else {
        const botMsg = { id: Date.now() + 1, speaker: 'bot', text: 'Failed to reach chat API', ts: new Date().toISOString() }
        setChatMessages((c) => [...c, botMsg])
      }
    } catch (e) {
      console.error('Chat request failed', e)
      const botMsg = { id: Date.now() + 1, speaker: 'bot', text: 'Chat request failed', ts: new Date().toISOString() }
      setChatMessages((c) => [...c, botMsg])
    } finally {
      setChatLoading(false)
    }
  }

  return (
    <div className="dashboard-grid">
      <div className="dashboard-left">
        <section className="wallet-section">
          <h2>Phantom Wallet</h2>
          {!walletStatus.installed ? (
            <div className="status error">
              <p><strong>Phantom not detected.</strong></p>
              <p>Install the Phantom browser extension, then refresh.</p>
            </div>
          ) : (
            <>
              <div className="wallet-row">
                <div>
                  <p><strong>Cluster:</strong> {solanaCluster}</p>
                  <p><strong>RPC:</strong> {rpcUrl}</p>
                  <p><strong>Address:</strong> {publicKey ? shortKey(publicKey, 6) : 'Not connected'}</p>
                </div>
                <div className="wallet-actions">
                  {!publicKey ? (
                    <button onClick={connectPhantom}>Connect Phantom</button>
                  ) : (
                    <>
                      <button onClick={refreshWalletData} disabled={tokenLoading || txLoading || solLoading}>
                        {(tokenLoading || txLoading || solLoading) ? 'Refreshing…' : 'Refresh'}
                      </button>
                      <button onClick={disconnectPhantom} className="secondary">Disconnect</button>
                    </>
                  )}
                </div>
              </div>

              <div className="wallet-row">
                <label className="rpc-label">
                  <strong>RPC URL</strong>
                  <input
                    value={rpcUrl}
                    onChange={(e) => setRpcUrl(e.target.value)}
                    placeholder="https://api.devnet.solana.com"
                  />
                </label>
              </div>
            </>
          )}
        </section>

        <section className="tokens-section">
          <h2>Balances</h2>
          {!publicKey ? (
            <p>Connect Phantom to load balances.</p>
          ) : (
            <>
              {solLoading ? (
                <p>Loading SOL balance…</p>
              ) : solError ? (
                <div className="status error"><p>{solError}</p></div>
              ) : (
                <div className="table">
                  <div className="table-head">
                    <div>Asset</div>
                    <div className="right">Price</div>
                    <div className="right">Amount</div>
                    <div className="right">Value</div>
                  </div>
                  <div className="table-row">
                    <div className="mono">SOL</div>
                    <div className="right mono">
                      {solPrice ? `$${solPrice.toFixed(4)}` : '—'}
                    </div>
                    <div className="right mono">{solBalance ?? '—'}</div>
                    <div className="right mono">
                      {solPrice && solBalance ? `$${(solPrice * solBalance).toFixed(2)}` : '—'}
                    </div>
                  </div>
                </div>
              )}

              <h3 className="subhead">SPL Tokens</h3>
              {tokenLoading ? (
                <p>Loading token balances…</p>
              ) : tokenError ? (
                <div className="status error"><p>{tokenError}</p></div>
              ) : tokens.length === 0 ? (
                <p>No SPL tokens found (or all balances are zero).</p>
              ) : (
                <div className="table">
                  <div className="table-head">
                    <div>Token</div>
                    <div className="right">Price</div>
                    <div className="right">Amount</div>
                    <div className="right">Value</div>
                  </div>
                  {tokens.map((t) => {
                    const metadata = tokenMetadata[t.mint]
                    const batch = tokenPrices[t.mint]
                    const price = (batch && batch.price) ? batch.price : (metadata?.price?.price ?? null)
                    const value = price && t.uiAmount ? (price * t.uiAmount).toFixed(2) : null
                    return (
                      <div className="table-row" key={t.pubkey}>
                        <div title={t.mint}>
                          <div><strong>{t.name || 'Unknown token'}</strong></div>
                          <div className="mono subtle">{shortKey(t.mint, 6)}</div>
                        </div>
                        <div className="right mono">
                          {price ? `$${price.toFixed(4)}` : '—'}
                        </div>
                        <div className="right mono">{t.uiAmount}</div>
                        <div className="right mono">
                          {value ? `$${value}` : '—'}
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
              <p className="hint">SOL is native; SPL tokens are mint + amount (minimal metadata).</p>
            </>
          )}
        </section>

        <section className="tx-section">
          <h2>Recent Transactions</h2>
          {!publicKey ? (
            <p>Connect Phantom to load transaction history.</p>
          ) : txLoading ? (
            <p>Loading recent transactions…</p>
          ) : txError ? (
            <div className="status error"><p>{txError}</p></div>
          ) : txs.length === 0 ? (
            <p>No recent transactions found.</p>
          ) : (
            <div className="table">
              <div className="table-head">
                <div>Signature</div>
                <div className="right">Status</div>
              </div>
              {txs.map((t) => (
                <div className="table-row" key={t.signature}>
                  <div className="mono" title={t.signature}>
                    <a
                      href={`https://solscan.io/tx/${t.signature}?cluster=${solanaCluster}`}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {shortKey(t.signature, 6)}
                    </a>
                    {t.blockTime ? (
                      <span className="subtle"> · {new Date(t.blockTime * 1000).toLocaleString()}</span>
                    ) : null}
                  </div>
                  <div className={`right ${t.err ? 'bad' : 'good'}`}>{t.err ? 'Failed' : 'Success'}</div>
                </div>
              ))}
            </div>
          )}
          <p className="hint">Parses up to 10 transactions to reduce RPC rate limits.</p>
        </section>

        <section className="status-section">
          <h2>API Status</h2>
          {health ? (
            <div className={`status ${health.status === 'healthy' ? 'healthy' : 'error'}`}>
              <p><strong>Status:</strong> {health.status}</p>
              {health.service && <p><strong>Service:</strong> {health.service}</p>}
            </div>
          ) : (
            <p>Checking API connection...</p>
          )}
        </section>

        <section className="action-section">
          <h2>Test API Connection</h2>
          <button onClick={fetchHello} disabled={loading}>
            {loading ? 'Loading...' : 'Call API'}
          </button>
          {message && (
            <div className="message">
              <p>{message}</p>
            </div>
          )}
        </section>
      </div>

      <aside className="dashboard-right">
        <div className="news-card">
          <h3>Recent News</h3>
          {newsLoading ? (
            <p>Loading news…</p>
          ) : newsError ? (
            <div className="status error"><p>{newsError}</p></div>
          ) : newsItems.length === 0 ? (
            <p>No recent events.</p>
          ) : (
            <div className="news-list">
              {newsItems.map((n) => (
                <div key={n.mint} className="news-item">
                  <div className="news-title">{n.title}</div>
                  <div className="news-desc">{n.description}</div>
                  <div className="news-time subtle mono">{new Date(n.timestamp).toLocaleString()}</div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="chat-card">
          <h3>Portfolio Chat</h3>
          <div className="chat-messages">
            {chatMessages.length === 0 ? (
              <p className="subtle">Ask a question about your portfolio, e.g. "Which of my tokens has the highest concentration of holders?"</p>
            ) : (
              chatMessages.map((m) => (
                <div key={m.id} className={`chat-msg ${m.speaker}`}>
                  <div className="chat-text">{m.text}</div>
                  <div className="chat-ts subtle">{new Date(m.ts).toLocaleString()}</div>
                </div>
              ))
            )}
          </div>

          <div className="chat-input-row">
            <input value={chatInput} onChange={(e) => setChatInput(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') { sendChatMessage(chatInput) } }} placeholder="Ask about your holdings…" />
            <button onClick={() => sendChatMessage(chatInput)} disabled={chatLoading}>{chatLoading ? 'Thinking…' : 'Send'}</button>
          </div>
        </div>
      </aside>
    </div>
  )
}

