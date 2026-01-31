import { createContext, useContext, useMemo, useEffect, useState, useCallback } from 'react'
import { Connection, PublicKey, clusterApiUrl } from '@solana/web3.js'

const TOKEN_PROGRAM_ID = new PublicKey('TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA')

function getDefaultRpcUrl() {
  return import.meta.env.VITE_SOLANA_RPC_URL || clusterApiUrl('devnet')
}

function shortKey(base58, chars = 4) {
  if (!base58) return ''
  return `${base58.slice(0, chars)}…${base58.slice(-chars)}`
}

function getTokenNameByMint(mint, cluster) {
  if (!mint) return null
  const REGISTRY = {
    devnet: {
      // Common devnet USDC mint
      '4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU': 'USD Coin (USDC)',
    },
    'mainnet-beta': {
      'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v': 'USD Coin (USDC)',
    },
  }
  // Prefer cluster-specific mapping
  if (REGISTRY?.[cluster] && REGISTRY[cluster][mint]) return REGISTRY[cluster][mint]
  // Fallback: search all clusters for a match
  for (const c of Object.keys(REGISTRY)) {
    if (REGISTRY[c] && REGISTRY[c][mint]) return REGISTRY[c][mint]
  }
  return null
}

const WalletContext = createContext(null)

export function WalletProvider({ children }) {
  const solanaCluster = import.meta.env.VITE_SOLANA_CLUSTER || 'devnet'
  const [rpcUrl, setRpcUrl] = useState(getDefaultRpcUrl())

  const connection = useMemo(() => new Connection(rpcUrl, 'confirmed'), [rpcUrl])

  const [walletStatus, setWalletStatus] = useState({ installed: false, connected: false })
  const [publicKey, setPublicKey] = useState(null) // base58 string

  const [solBalance, setSolBalance] = useState(null)
  const [solLoading, setSolLoading] = useState(false)
  const [solError, setSolError] = useState('')

  const [tokens, setTokens] = useState([])
  const [tokenLoading, setTokenLoading] = useState(false)
  const [tokenError, setTokenError] = useState('')

  const [txs, setTxs] = useState([])
  const [txLoading, setTxLoading] = useState(false)
  const [txError, setTxError] = useState('')

  useEffect(() => {
    const provider = window?.solana
    const installed = Boolean(provider?.isPhantom)
    setWalletStatus((s) => ({ ...s, installed }))

    if (!installed) return

    const onConnect = (pk) => {
      const base58 = pk?.toBase58?.() || pk?.toString?.() || ''
      setPublicKey(base58)
      setWalletStatus((s) => ({ ...s, connected: true }))
    }
    const onDisconnect = () => {
      setPublicKey(null)
      setWalletStatus((s) => ({ ...s, connected: false }))
      setSolBalance(null)
      setTokens([])
      setTxs([])
    }

    provider.on?.('connect', onConnect)
    provider.on?.('disconnect', onDisconnect)

    ;(async () => {
      try {
        const resp = await provider.connect({ onlyIfTrusted: true })
        const pk = resp?.publicKey || provider.publicKey
        if (pk) onConnect(pk)
      } catch {
        // ignore
      }
    })()

    return () => {
      provider.removeListener?.('connect', onConnect)
      provider.removeListener?.('disconnect', onDisconnect)
    }
  }, [])

  const connectPhantom = useCallback(async () => {
    const provider = window?.solana
    if (!provider?.isPhantom) {
      setTokenError('Phantom Wallet not detected. Install the Phantom browser extension first.')
      return
    }
    setTokenError('')
    setTxError('')
    try {
      const resp = await provider.connect()
      const pk = resp?.publicKey || provider.publicKey
      if (pk?.toBase58) setPublicKey(pk.toBase58())
      setWalletStatus((s) => ({ ...s, connected: true }))
    } catch (e) {
      console.error('Phantom connect failed:', e)
      setTokenError('Connection request was rejected or failed.')
    }
  }, [])

  const disconnectPhantom = useCallback(async () => {
    const provider = window?.solana
    try {
      await provider?.disconnect?.()
    } finally {
      setPublicKey(null)
      setWalletStatus((s) => ({ ...s, connected: false }))
      setSolBalance(null)
      setTokens([])
      setTxs([])
    }
  }, [])

  const fetchSolBalance = useCallback(async () => {
    if (!publicKey) return
    setSolLoading(true)
    setSolError('')
    try {
      const owner = new PublicKey(publicKey)
      const lamports = await connection.getBalance(owner, 'confirmed')
      setSolBalance(lamports / 1_000_000_000)
    } catch (e) {
      console.error('Failed to fetch SOL balance:', e)
      const msg = String(e?.message || e)
      if (msg.includes('403') || msg.toLowerCase().includes('forbidden')) {
        setSolError('Solana RPC returned 403 (forbidden). Falling back to server proxy.')
        // Fallback: call backend RPC proxy
        try {
          const resp = await fetch(`/api/rpc/balance?owner=${publicKey}&cluster=${solanaCluster}`)
          if (resp.ok) {
            const data = await resp.json()
            setSolBalance((data.balance ?? 0) / 1_000_000_000)
          } else {
            setSolError('Failed to fetch SOL balance from server proxy.')
          }
        } catch (e2) {
          console.error('Proxy balance fetch failed', e2)
          setSolError('Failed to fetch SOL balance (proxy error).')
        }
      } else {
        setSolError('Failed to fetch SOL balance.')
      }
    } finally {
      setSolLoading(false)
    }
  }, [connection, publicKey, solanaCluster])

  const fetchTokens = useCallback(async () => {
    if (!publicKey) return
    setTokenLoading(true)
    setTokenError('')
    try {
      const owner = new PublicKey(publicKey)
      const resp = await connection.getParsedTokenAccountsByOwner(owner, { programId: TOKEN_PROGRAM_ID })
      const parsed = resp.value
        .map((acc) => {
          const info = acc.account.data.parsed?.info
          const mint = info?.mint
          const tokenAmount = info?.tokenAmount
          const uiAmount = tokenAmount?.uiAmount
          const decimals = tokenAmount?.decimals
          const amount = tokenAmount?.amount
          return {
            pubkey: acc.pubkey.toBase58(),
            mint,
            name: getTokenNameByMint(mint, solanaCluster),
            uiAmount,
            decimals,
            amount,
          }
        })
        .filter((t) => t.mint && (t.uiAmount ?? 0) > 0)
        .sort((a, b) => (b.uiAmount ?? 0) - (a.uiAmount ?? 0))
      setTokens(parsed)
    } catch (e) {
      console.error('Failed to fetch token accounts:', e)
      const msg = String(e?.message || e)
      if (msg.includes('403') || msg.toLowerCase().includes('forbidden')) {
        setTokenError(
          'Solana RPC returned 403 (forbidden). Falling back to server proxy for token accounts.'
        )
        // fallback to server-side proxy
        try {
          const resp = await fetch(`/api/rpc/tokens?owner=${publicKey}&cluster=${solanaCluster}`)
          if (resp.ok) {
            const data = await resp.json()
            // data likely contains a 'value' array from getParsedTokenAccountsByOwner or an equivalent
            const v = data.get('value') || data?.value || []
            const parsed = (v || []).map((acc) => {
              const info = acc?.account?.data?.parsed?.info || acc?.parsed?.info || acc?.info || {}
              const tokenAmount = info?.tokenAmount || {}
              return {
                pubkey: acc?.pubkey || acc?.pubkey?.toString?.() || null,
                mint: info?.mint || null,
                name: getTokenNameByMint(info?.mint, solanaCluster),
                uiAmount: tokenAmount?.uiAmount || null,
                decimals: tokenAmount?.decimals || null,
                amount: tokenAmount?.amount || null,
              }
            }).filter((t) => t.mint && (t.uiAmount ?? 0) > 0)
            setTokens(parsed)
          } else {
            setTokenError('Failed to fetch token balances from server proxy')
          }
        } catch (e2) {
          console.error('Proxy tokens fetch failed', e2)
          setTokenError('Failed to fetch token balances (proxy error).')
        }
      } else {
        setTokenError('Failed to fetch token balances (RPC error or rate limit).')
      }
    } finally {
      setTokenLoading(false)
    }
  }, [connection, publicKey, solanaCluster])

  const fetchTransactions = useCallback(async () => {
    if (!publicKey) return
    setTxLoading(true)
    setTxError('')
    try {
      const addr = new PublicKey(publicKey)
      const sigs = await connection.getSignaturesForAddress(addr, { limit: 20 })
      const limit = 10
      const results = []
      for (const s of sigs.slice(0, limit)) {
        const parsedTx = await connection.getParsedTransaction(s.signature, {
          maxSupportedTransactionVersion: 0,
          commitment: 'confirmed',
        })
        results.push({
          signature: s.signature,
          slot: s.slot,
          blockTime: s.blockTime,
          err: s.err,
          memo: s.memo,
          feeLamports: parsedTx?.meta?.fee ?? null,
          instructions: parsedTx?.transaction?.message?.instructions?.length ?? null,
        })
      }
      setTxs(results)
    } catch (e) {
      console.error('Failed to fetch transactions:', e)
      const msg = String(e?.message || e)
      if (msg.includes('403') || msg.toLowerCase().includes('forbidden')) {
        setTxError('Solana RPC returned 403 (forbidden). Falling back to server proxy for transactions.')
        try {
          const resp = await fetch(`/api/rpc/txs?owner=${publicKey}&cluster=${solanaCluster}&limit=10`)
          if (resp.ok) {
            const data = await resp.json()
            const list = (data.transactions || []).map((t) => ({
              signature: t.signature,
              slot: t.meta?.slot || null,
              blockTime: t.meta?.blockTime || null,
              err: t.meta?.err || null,
              memo: null,
              feeLamports: t.tx?.meta?.fee ?? null,
              instructions: t.tx?.transaction?.message?.instructions?.length ?? null,
            }))
            setTxs(list)
          } else {
            setTxError('Failed to fetch transactions from server proxy')
          }
        } catch (e2) {
          console.error('Proxy transactions fetch failed', e2)
          setTxError('Failed to fetch transactions (proxy error).')
        }
      } else {
        setTxError('Failed to fetch transaction history (RPC error or rate limit).')
      }
    } finally {
      setTxLoading(false)
    }
  }, [connection, publicKey, solanaCluster])

  const refreshWalletData = useCallback(async () => {
    await Promise.all([fetchSolBalance(), fetchTokens(), fetchTransactions()])
  }, [fetchSolBalance, fetchTokens, fetchTransactions])

  useEffect(() => {
    if (!publicKey) return
    refreshWalletData()
  }, [publicKey, rpcUrl, refreshWalletData])

  const value = {
    solanaCluster,
    rpcUrl,
    setRpcUrl,
    connection,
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
  }

  return <WalletContext.Provider value={value}>{children}</WalletContext.Provider>
}

export function useWallet() {
  const ctx = useContext(WalletContext)
  if (!ctx) throw new Error('useWallet must be used within WalletProvider')
  return ctx
}

