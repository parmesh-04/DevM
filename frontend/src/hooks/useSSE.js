import { useState, useCallback, useRef } from 'react'

const API_URL = import.meta.env.VITE_API_URL || ''

/**
 * Custom hook for consuming Server-Sent Events (SSE) streams.
 * Supports both GET and POST SSE via fetch + ReadableStream.
 */
export function useSSE() {
  const [isStreaming, setIsStreaming] = useState(false)
  const [error, setError] = useState(null)
  const abortRef = useRef(null)

  const startStream = useCallback(async ({ url, method = 'GET', body = null, onEvent, onDone, onError }) => {
    setIsStreaming(true)
    setError(null)

    const abortController = new AbortController()
    abortRef.current = abortController

    try {
      const fetchOptions = {
        method,
        signal: abortController.signal,
        headers: {},
      }

      if (body && method === 'POST') {
        fetchOptions.headers['Content-Type'] = 'application/json'
        fetchOptions.body = JSON.stringify(body)
      }

      const res = await fetch(`${API_URL}${url}`, fetchOptions)

      if (!res.ok) {
        throw new Error(`HTTP ${res.status}: ${res.statusText}`)
      }

      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        let currentEvent = 'message'

        for (const line of lines) {
          if (line.startsWith('event: ')) {
            currentEvent = line.slice(7).trim()
          } else if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.slice(6))
              onEvent?.({ event: currentEvent, data })
            } catch {
              onEvent?.({ event: currentEvent, data: line.slice(6) })
            }
          }
        }
      }

      onDone?.()
    } catch (err) {
      if (err.name !== 'AbortError') {
        setError(err.message)
        onError?.(err)
      }
    } finally {
      setIsStreaming(false)
      abortRef.current = null
    }
  }, [])

  const stopStream = useCallback(() => {
    abortRef.current?.abort()
  }, [])

  return { isStreaming, error, startStream, stopStream }
}

export default useSSE
