import { useEffect, useMemo, useState } from 'react'
import { PublicKey } from '@solana/web3.js'
import { useWallet } from '../contexts/WalletContext.jsx'

function pct(n) {
  if (n == null || Number.isNaN(n)) return '—'
  return `${(n * 100).toFixed(2)}%`
}

function formatNumber(n) {
  if (n == null || Number.isNaN(n)) return '—'
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 6 }).format(n)
}

function scoreToPercent(score, minScore, maxScore) {
  if (score == null) return 0
  if (maxScore === minScore) return 0
  const clamped = Math.max(minScore, Math.min(maxScore, score))
  return ((clamped - minScore) / (maxScore - minScore)) * 100
}

function CheckRow({ ok, title, description, extra }) {
  return (
    <div className={`check-row ${ok === true ? 'ok' : ok === false ? 'bad' : 'na'}`}>
      <div className="check-icon">{ok === true ? '✔' : ok === false ? '✖' : '•'}</div>
      <div className="check-body">
        <div className="check-title">{title}</div>
        {description ? <div className="check-desc">{description}</div> : null}
        {extra ? <div className="check-extra mono subtle">{extra}</div> : null}
      </div>
    </div>
  )
}

export default function TokenChecks() {
  const { connection, publicKey, tokens, solanaCluster, shortKey } = useWallet()

  // Build selectable assets (SOL + SPL tokens)
  const assets = useMemo(() => {
    const base = []
    if (publicKey) base.push({ kind: 'SOL', symbol: 'SOL', name: 'Solana', mint: null })
    for (const t of tokens) {
      base.push({
        kind: 'SPL',
        name: t.name || 'Unknown token',
        symbol: (t.name || '').includes('(USDC)') ? 'USDC' : '',
        mint: t.mint,
        amount: t.uiAmount,
      })
    }
    return base
  }, [publicKey, tokens])

  // Assessment cache: mint -> assess result
  const [assessments, setAssessments] = useState({})
  const [assessLoading, setAssessLoading] = useState(false)

  useEffect(() => {
    // Auto-fetch assessments for SPL tokens
    const spl = assets.filter((a) => a.kind === 'SPL')
    if (!publicKey || spl.length === 0) return

    let cancelled = false
    ;(async () => {
      setAssessLoading(true)
      try {
        const pairs = await Promise.all(
          spl.map(async (a) => {
            try {
              const resp = await fetch(`/api/token/analyze?mint=${a.mint}&cluster=${solanaCluster}`)
              if (!resp.ok) return [a.mint, { available: false, message: 'server error' }]
              const data = await resp.json()
              const assess = data.llm?.assess
              if (assess && assess.available && assess.result) {
                return [a.mint, assess.result]
              }
              return [a.mint, { available: false, message: assess?.message || 'no assessment' }]
            } catch (e) {
              return [a.mint, { available: false, message: String(e) }]
            }
          })
        )
        if (!cancelled) setAssessments(Object.fromEntries(pairs))
      } finally {
        if (!cancelled) setAssessLoading(false)
      }
    })()

    return () => {
      cancelled = true
    }
  }, [assets, publicKey, solanaCluster])

  const [selectedMint, setSelectedMint] = useState(null)
  const [activeTab, setActiveTab] = useState('code') // 'code' | 'market'

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [overview, setOverview] = useState(null)
  const [codeChecks, setCodeChecks] = useState([])
  const [marketChecks, setMarketChecks] = useState([])
  
  // Token metadata cache: mint -> metadata result
  const [tokenMetadata, setTokenMetadata] = useState({})

  // Assessment UI state
  const [assessing, setAssessing] = useState(false)
  const [assessError, setAssessError] = useState('')

  // Q&A state
  const [questionInput, setQuestionInput] = useState('')
  const [questionAnswer, setQuestionAnswer] = useState(null)
  const [questionLoading, setQuestionLoading] = useState(false)

  const requestAssessment = async () => {
    if (!selectedMint) return
    setAssessError('')
    setAssessing(true)
    try {
      const resp = await fetch(`/api/token/analyze?mint=${selectedMint}&cluster=${solanaCluster}`)
      if (resp.ok) {
        const data = await resp.json()
        // Replace or merge llm.assess into overview
        setOverview((prev) => ({ ...prev, llm: data.llm }))
      } else {
        setAssessError('Failed to run assessment on server.')
      }
    } catch (e) {
      console.error('Assessment request failed', e)
      setAssessError('Failed to run assessment (network error).')
    } finally {
      setAssessing(false)
    }
  }

  const askQuestion = async () => {
    const text = String(questionInput || '').trim()
    if (!text || !selectedMint) return
    setQuestionLoading(true)
    setQuestionAnswer(null)
    try {
      const payload = {
        message: text,
        context: { publicKey, tokens, selectedMint, overview, codeChecks, marketChecks, cluster: solanaCluster },
      }
      const resp = await fetch(`/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (resp.ok) {
        const data = await resp.json()
        // Data formats can vary depending on MCP or OpenAI fallback
        let answer = null
        if (data.available && data.result) {
          const r = data.result
          answer = r.answer || r.text || (r.result && (r.result.answer || r.result.text)) || JSON.stringify(r)
        } else {
          answer = data.message || 'Chat unavailable.'
        }
        setQuestionAnswer(answer)
      } else {
        setQuestionAnswer('Failed to reach chat API')
      }
    } catch (e) {
      console.error('Chat failed', e)
      setQuestionAnswer('Chat request failed')
    } finally {
      setQuestionLoading(false)
    }
  }

  // Auto-select first SPL token (if any)
  useEffect(() => {
    if (selectedMint) return
    const firstSpl = assets.find((a) => a.kind === 'SPL')
    if (firstSpl?.mint) setSelectedMint(firstSpl.mint)
  }, [assets, selectedMint])

  // Fetch token metadata for selected mint
  useEffect(() => {
    if (!publicKey || !selectedMint) return
    
    let cancelled = false
    ;(async () => {
      try {
        let resp = await fetch(`/api/token/metadata?mint=${selectedMint}&cluster=${solanaCluster}`)
        // If not found on the selected cluster, try devnet as a fallback (useful for devnet-only mints)
        if (resp && resp.status === 404 && solanaCluster !== 'devnet') {
          console.debug('Token metadata not found on selected cluster, retrying on devnet for', selectedMint)
          resp = await fetch(`/api/token/metadata?mint=${selectedMint}&cluster=devnet`)
        }
        if (!resp.ok) return
        const data = await resp.json()
        if (!cancelled) setTokenMetadata(data)
      } catch (e) {
        console.error('Error fetching token metadata', e)
      }
    })()
    
    return () => { cancelled = true }
  }, [publicKey, selectedMint, solanaCluster])

  useEffect(() => {
    if (!publicKey) return
    if (!selectedMint) return

    let cancelled = false
    ;(async () => {
      setLoading(true)
      setError('')
      setOverview(null)
      setCodeChecks([])
      setMarketChecks([])
      try {
        const mintPk = new PublicKey(selectedMint)

        // Use parsed account info so we don't depend on Node-only SPL Token layouts.
        const parsedInfoResp = await connection.getParsedAccountInfo(mintPk, {
          commitment: 'confirmed',
        })
        const parsed = parsedInfoResp.value
        if (!parsed) throw new Error('Mint account not found on this cluster.')

        const info = parsed.data?.parsed?.info
        if (!info) throw new Error('Mint account is not in parsed format.')

        const decimals = info.decimals
        const rawSupply = Number(info.supply)
        const supplyUi = rawSupply / 10 ** decimals
        const mintAuthorityStr = info.mintAuthority || null
        const freezeAuthorityStr = info.freezeAuthority || null
        const mintAuthDisabled = mintAuthorityStr == null
        const freezeAuthDisabled = freezeAuthorityStr == null

        // Debug logging
        console.log('🔍 Token Analysis Debug:', {
          mint: selectedMint,
          cluster: solanaCluster,
          mintAuthority: mintAuthorityStr,
          freezeAuthority: freezeAuthorityStr,
          mintAuthDisabled,
          freezeAuthDisabled,
        })

        // Holders distribution (approx) from largest accounts - try backend proxy first
        let balances = []
        let top3Ratio = null
        let top10Ratio = null
        
        try {
          // Try backend proxy first to avoid rate limits
          const proxyResp = await fetch(`/api/rpc/largest_accounts?mint=${selectedMint}&cluster=${solanaCluster}`)
          if (proxyResp.ok) {
            const proxyData = await proxyResp.json()
            balances = (proxyData.value || []).map((v) => Number(v.amount) / 10 ** decimals)
          } else {
            // Fallback to direct RPC call
            const largest = await connection.getTokenLargestAccounts(mintPk, 'confirmed')
            balances = largest.value.map((v) => Number(v.amount) / 10 ** decimals)
          }
          
          const top3 = balances.slice(0, 3).reduce((a, b) => a + b, 0)
          const top10 = balances.slice(0, 10).reduce((a, b) => a + b, 0)
          top3Ratio = supplyUi > 0 ? top3 / supplyUi : null
          top10Ratio = supplyUi > 0 ? top10 / supplyUi : null
        } catch (largestErr) {
          console.warn('Failed to fetch largest accounts (rate limited or unavailable):', largestErr)
          // Continue without holder distribution data
        }

        // Metadata mutability & token-2022 transfer fee require deeper parsing; mark as unavailable for now.
        const metadataMutable = null
        const isToken2022 = false
        const transferFeeCheck = null

        const codeScoreMax = 80
        const codeScoreMin = -80
        // Simple scoring heuristic (template): start at 0, add/subtract based on checks we can confirm.
        let score = 0
        score += mintAuthDisabled ? 20 : -20
        score += freezeAuthDisabled ? 20 : -20
        score += isToken2022 ? 0 : 0

        const code = [
          {
            ok: mintAuthDisabled,
            title: mintAuthDisabled ? 'Token Minting Authority is Disabled' : 'Token Minting Authority is Enabled',
            description:
              mintAuthDisabled
                ? 'This check assesses if a token supply can be increased by minting new tokens by a mint authority. Analysis shows that more tokens cannot be minted, reducing risks of supply expansion, dilution, inflation, and potential dump risk.'
                : 'This check assesses if a token supply can be increased by minting new tokens by a mint authority. Analysis shows that more tokens can be minted, posing risks of supply expansion, dilution, inflation, and potential dump risk.',
            extra: mintAuthorityStr || null,
          },
          {
            ok: freezeAuthDisabled,
            title: freezeAuthDisabled ? 'Token Freezing Authority is Disabled' : 'Token Freezing Authority is Enabled',
            description:
              freezeAuthDisabled
                ? 'This check assesses if a token holdings of users can be frozen by a freezing authority. Analysis shows that authority for freezing holders tokens is disabled. Token balances of holder cannot be frozen and would be able to transfer/sell.'
                : 'This check assesses if a token holdings of users can be frozen by a freezing authority. Analysis shows that authority for freezing holders tokens is enabled. Token balances of holder can be frozen and would not be able to transfer/sell.',
            extra: freezeAuthorityStr || null,
          },
          {
            ok: metadataMutable == null ? null : !metadataMutable,
            title: metadataMutable == null ? 'Token Metadata is Mutable' : (metadataMutable ? 'Token Metadata is Mutable' : 'Token Metadata is Immutable'),
            description:
              metadataMutable == null
                ? 'Unable to determine metadata mutability. Metaplex metadata account not yet decoded in this implementation.'
                : metadataMutable
                ? "The token's metadata can be changed at any time. While useful for updates, this poses risks of altering critical details unexpectedly or maliciously, potentially misleading users about the token's characteristics."
                : "The token's metadata cannot be changed, ensuring that critical details like name, symbol, and logo remain constant and trustworthy.",
            extra: metadataMutable == null ? null : (metadataMutable ? 'Metadata can be modified' : 'Metadata is locked'),
          },
          {
            ok: transferFeeCheck,
            title: transferFeeCheck ? 'Transfer Fee is not Modifiable' : 'Transfer Fee Status Unknown',
            description: transferFeeCheck
              ? 'This check determines if the owner can modify the token\'s transfer fee. Analysis shows that the authority to change the transfer fee is disabled, ensuring that the transfer fee remains constant as it is now and cannot be altered by the owner.'
              : 'This check determines if the owner can modify the token\'s transfer fee. Token-2022 transfer-fee extensions are not yet parsed in this implementation.',
            extra: transferFeeCheck ? 'Transfer fee authority disabled' : 'program: SPL Token',
          },
        ]

        // Market checks (best-effort)
        // Jupiter Price API v3 requires an API key; so we show "Unavailable" unless user provides it.
        const jupKey = import.meta.env.VITE_JUP_API_KEY
        let price = null
        let priceErr = null
        if (jupKey) {
          try {
            const res = await fetch(`https://api.jup.ag/price/v3?ids=${mintPk.toBase58()}`, {
              headers: { 'x-api-key': jupKey },
            })
            if (!res.ok) throw new Error(`Jupiter price HTTP ${res.status}`)
            const data = await res.json()
            const entry = data?.[mintPk.toBase58()]
            price = entry?.price ?? null
          } catch (e) {
            priceErr = String(e?.message || e)
          }
        }

        const marketScoreMax = 260
        const marketScoreMin = -210
        const marketScore = null

        const market = [
          {
            label: 'Total Supply',
            value: formatNumber(supplyUi),
          },
          {
            label: 'Top 3 Holders Ratio',
            value: pct(top3Ratio),
          },
          {
            label: 'Top 10 Holders Ratio',
            value: pct(top10Ratio),
          },
          {
            label: 'Price (Jupiter)',
            value: jupKey ? (price != null ? `$${formatNumber(price)}` : 'Unavailable') : 'Requires VITE_JUP_API_KEY',
            note: jupKey && priceErr ? priceErr : null,
          },
        ]

        if (cancelled) return
        setOverview({
          mint: mintPk.toBase58(),
          program: isToken2022 ? 'Token-2022' : 'SPL Token',
          decimals,
          supplyUi,
          codeScore: score,
          codeScoreMin,
          codeScoreMax,
          marketScore,
          marketScoreMin,
          marketScoreMax,
          top3Ratio,
          top10Ratio,
        })
        setCodeChecks(code)
        setMarketChecks(market)

        // Request server-side token analysis (includes optional LLM/MCP step)
        try {
          const resp = await fetch(`/api/token/analyze?mint=${mintPk.toBase58()}&cluster=${solanaCluster}`)
          if (resp.ok) {
            const data = await resp.json()
            // If the server returned authoritative checks/overview, use them to populate the UI
            if (data.overview) setOverview(data.overview)
            if (Array.isArray(data.codeChecks)) setCodeChecks(data.codeChecks)
            if (Array.isArray(data.marketChecks)) setMarketChecks(data.marketChecks)
            // attach LLM results if present
            setOverview((prev) => ({ ...prev, llm: data.llm }))
          } else {
            console.warn('Token analyze API returned non-OK', resp.status)
          }
        } catch (e) {
          console.warn('Failed to call token analyze API', e)
        }

      } catch (e) {
        if (cancelled) return
        console.error(e)
        setError(String(e?.message || e))
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()

    return () => {
      cancelled = true
    }
  }, [connection, publicKey, selectedMint])

  return (
    <div className="checks-layout">
      <section className="checks-sidebar">
        <h2>Your Tokens</h2>
        {!publicKey ? (
          <p>Connect Phantom first.</p>
        ) : assets.length === 0 ? (
          <p>No tokens found.</p>
        ) : (
          <div className="token-list">
            {assets
              .filter((a) => a.kind === 'SPL')
              .map((a) => (
                <button
                  key={a.mint}
                  className={`token-item ${a.mint === selectedMint ? 'active' : ''}`}
                  onClick={() => setSelectedMint(a.mint)}
                >
                  <div className="token-item-top">
                    <div>
                      <div className="token-name">{a.name}</div>
                      {assessments[a.mint] && assessments[a.mint].available ? (
                        <div className="assess-badge">{assessments[a.mint].recommendation} · {new Date(assessments[a.mint].assessed_at || Date.now()).toLocaleDateString()}</div>
                      ) : null}
                    </div>
                    <div className="token-amt mono">{formatNumber(a.amount)}</div>
                  </div>
                  <div className="token-mint mono subtle">{shortKey(a.mint, 8)}</div>
                </button>
              ))}
          </div>
        )}
        <p className="hint">This page analyzes SPL tokens (not SOL).</p>
      </section>

      <section className="checks-main">
        <div className="checks-header">
          <div>
            <h2>Token Checks</h2>
            {overview?.mint ? (
              <div className="subtle mono">
                Mint: {shortKey(overview.mint, 10)} · Program: {overview.program} · Cluster: {solanaCluster}
              </div>
            ) : null}
          </div>

          {tokenMetadata && Object.keys(tokenMetadata).length > 0 ? (
            <div className="metadata-card">
              <div className="metadata-head">
                <div className="metadata-title">Token Metadata</div>
              </div>
              <div className="metadata-body">
                <div className="kv-grid">
                  {tokenMetadata.price?.price ? (
                    <div className="kv">
                      <div className="kv-k">Price</div>
                      <div className="kv-v mono">${tokenMetadata.price.price.toFixed(6)}</div>
                    </div>
                  ) : null}
                  {tokenMetadata.analysis?.supply_ui ? (
                    <div className="kv">
                      <div className="kv-k">Total Supply</div>
                      <div className="kv-v mono">{formatNumber(tokenMetadata.analysis.supply_ui)}</div>
                    </div>
                  ) : null}
                  {tokenMetadata.analysis?.holder_top_3_ratio ? (
                    <div className="kv">
                      <div className="kv-k">Top 3 Holders</div>
                      <div className="kv-v mono">{pct(tokenMetadata.analysis.holder_top_3_ratio)}</div>
                    </div>
                  ) : null}
                  {tokenMetadata.analysis?.holder_top_10_ratio ? (
                    <div className="kv">
                      <div className="kv-k">Top 10 Holders</div>
                      <div className="kv-v mono">{pct(tokenMetadata.analysis.holder_top_10_ratio)}</div>
                    </div>
                  ) : null}
                </div>
              </div>
            </div>
          ) : null}

          <div className="assessment-card">
            <div className="assessment-head">
              <div className="assessment-title">Investability Assessment</div>
              <div>
                <button className="small" onClick={requestAssessment} disabled={assessing}>
                  {assessing ? 'Assessing…' : 'Re-assess'}
                </button>
              </div>
            </div>

            {assessError ? (
              <div className="status error"><p>{assessError}</p></div>
            ) : overview?.llm?.assess ? (
              overview.llm.assess.available ? (
                <div className="assessment-body">
                  <div className="score-pill">Score: {overview.llm.assess.result.score}</div>
                  <div className="subtle">Recommendation: {overview.llm.assess.result.recommendation}</div>
                  <div className="kv-grid" style={{ marginTop: '0.75rem' }}>
                    {overview.llm.assess.result.reasons && Array.isArray(overview.llm.assess.result.reasons) && overview.llm.assess.result.reasons.length > 0 ? (
                      <div className="kv">
                        <div className="kv-k">Reasons</div>
                        <div className="kv-v mono">
                          {overview.llm.assess.result.reasons.map((r, i) => (
                            <div key={i}>{r}</div>
                          ))}
                        </div>
                      </div>
                    ) : null}
                    <div className="kv">
                      <div className="kv-k">Score</div>
                      <div className="kv-v mono">{overview.llm.assess.result.score}</div>
                      <div className="kv-note subtle mono">{overview.llm.assess.result.recommendation}</div>
                    </div>
                  </div>

                  <div className="ask-row" style={{ marginTop: '0.75rem' }}>
                    <input value={questionInput} onChange={(e) => setQuestionInput(e.target.value)} placeholder="Ask LLM about this token (e.g. 'Is this likely a rug pull?')" />
                    <button className="small" onClick={askQuestion} disabled={questionLoading}>{questionLoading ? 'Thinking…' : 'Ask LLM'}</button>
                  </div>

                  {questionAnswer ? (
                    <div className="answer-box" style={{ marginTop: '0.5rem' }}>
                      <div className="answer-text">{questionAnswer}</div>
                    </div>
                  ) : null}
                </div>
              ) : (
                <div className="status error"><p>{overview.llm.assess.message || 'Assessment unavailable.'}</p></div>
              )
            ) : (
              <p className="subtle">No assessment available. Click “Re-assess” to run the server-side analysis.</p>
            )}
          </div>

          <div className="tabs">
            <button className={activeTab === 'code' ? 'tab active' : 'tab'} onClick={() => setActiveTab('code')}>
              Code Checks
            </button>
            <button className={activeTab === 'market' ? 'tab active' : 'tab'} onClick={() => setActiveTab('market')}>
              Market Checks
            </button>
          </div>
        </div>

        {!publicKey ? (
          <div className="status error"><p>Connect Phantom to view token checks.</p></div>
        ) : !selectedMint ? (
          <p>Select a token from the left.</p>
        ) : loading ? (
          <p>Loading token analysis…</p>
        ) : error ? (
          <div className="status error"><p>{error}</p></div>
        ) : !overview ? (
          <p>No data.</p>
        ) : activeTab === 'code' ? (
          <>
            <div className="score-card">
              <div className="score-left">
                <div className="score-title">Code Score</div>
                <div className="score-subtle">
                  Max: {overview.codeScoreMax} · Min: {overview.codeScoreMin}
                </div>
              </div>
              <div className="score-right">
                <div className="score-pill">{scoreToPercent(overview.codeScore, overview.codeScoreMin, overview.codeScoreMax).toFixed(2)}%</div>
                <div className="score-bar">
                  <div
                    className="score-bar-fill"
                    style={{ width: `${scoreToPercent(overview.codeScore, overview.codeScoreMin, overview.codeScoreMax)}%` }}
                  />
                </div>
                <div className="score-subtle mono">{overview.codeScore}/{overview.codeScoreMax}</div>
              </div>
            </div>

            <div className="checks-card">
              <div className="checks-card-head">
                <div className="checks-card-title">Ownership Permissions</div>
                <div className="checks-card-subtle">Available checks: {codeChecks.filter((c) => c.ok !== null).length}/{codeChecks.length}</div>
              </div>
              {codeChecks.map((c) => (
                <CheckRow key={c.title} ok={c.ok} title={c.title} description={c.description} extra={c.extra} />
              ))}
            </div>
          </>
        ) : (
          <>
            <div className="score-card">
              <div className="score-left">
                <div className="score-title">Market Score</div>
                <div className="score-subtle">
                  Max: {overview.marketScoreMax} · Min: {overview.marketScoreMin}
                </div>
              </div>
              <div className="score-right">
                <div className="score-pill">{overview.marketScore == null ? '—' : `${scoreToPercent(overview.marketScore, overview.marketScoreMin, overview.marketScoreMax).toFixed(2)}%`}</div>
                <div className="score-bar">
                  <div
                    className="score-bar-fill"
                    style={{
                      width: `${overview.marketScore == null ? 0 : scoreToPercent(overview.marketScore, overview.marketScoreMin, overview.marketScoreMax)}%`,
                    }}
                  />
                </div>
                <div className="score-subtle mono">{overview.marketScore == null ? '—' : `${overview.marketScore}/${overview.marketScoreMax}`}</div>
              </div>
            </div>

            <div className="checks-card">
              <div className="checks-card-head">
                <div className="checks-card-title">Market / Distribution</div>
                <div className="checks-card-subtle">On-chain + optional Jupiter price</div>
              </div>
              <div className="kv-grid">
                {marketChecks.map((m) => (
                  <div key={m.label} className="kv">
                    <div className="kv-k">{m.label}</div>
                    <div className="kv-v mono">{m.value}</div>
                    {m.note ? <div className="kv-note subtle mono">{m.note}</div> : null}
                  </div>
                ))}
              </div>
              <p className="hint">
                For “price/volume/market cap” like your screenshots, you’ll typically use an indexer/API (Jupiter requires `VITE_JUP_API_KEY`).
              </p>
            </div>
          </>
        )}
      </section>
    </div>
  )
}

