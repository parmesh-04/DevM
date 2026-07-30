import { create } from 'zustand'
import { persist, createJSONStorage } from 'zustand/middleware'

const API_URL = import.meta.env.VITE_API_URL || ''

const useStore = create(
  persist(
    (set, get) => ({
      // App state: 'LANDING', 'INDEXING', 'CHATTING'
      appState: 'LANDING',
      setAppState: (state) => set({ appState: state }),

      // Current repo
      currentRepo: null,
      setCurrentRepo: (repo) => set({ currentRepo: repo }),

      // Repos list
      repos: [],
      setRepos: (repos) => set({ repos }),

      // Messages
      messages: [],
      addMessage: (message) => set((state) => ({
        messages: [...state.messages, { ...message, id: Date.now() + Math.random(), timestamp: Date.now() }]
      })),
      updateLastMessage: (content) => set((state) => {
        const msgs = [...state.messages]
        if (msgs.length > 0 && msgs[msgs.length - 1].role === 'assistant') {
          msgs[msgs.length - 1] = { ...msgs[msgs.length - 1], content }
        }
        return { messages: msgs }
      }),
      clearMessages: () => set({ messages: [] }),

      // Streaming state
      isStreaming: false,
      setIsStreaming: (val) => set({ isStreaming: val }),

      // AbortController for cancelling in-flight streams
      abortController: null,

      // Ingestion progress
      ingestionProgress: null,
      setIngestionProgress: (progress) => set({ ingestionProgress: progress }),

      // Indexed files for the current repo (used by FileTree)
      indexedFiles: [],
      setIndexedFiles: (files) => set({ indexedFiles: files }),

      // Sidebar state
      sidebarOpen: true,
      toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),

      // Loading state when switching repos
      isLoadingRepo: false,

      // Toast notifications
      toasts: [],
      showToast: (message, type = 'error') => {
        const id = Date.now()
        set((state) => ({
          toasts: [...state.toasts, { id, message, type }]
        }))
        setTimeout(() => get().dismissToast(id), type === 'error' ? 5000 : 3000)
      },
      dismissToast: (id) => {
        set((state) => ({ toasts: state.toasts.filter(t => t.id !== id) }))
      },

      //  Actions 

      // Fetch repos list
      fetchRepos: async () => {
        try {
          const res = await fetch(`${API_URL}/api/repos`)
          const data = await res.json()
          set({ repos: data.repos || [] })
        } catch (err) {
          console.error('Failed to fetch repos:', err)
        }
      },

      // Fetch files for a specific repo (for FileTree)
      fetchRepoFiles: async (repoId) => {
        try {
          const res = await fetch(`${API_URL}/api/repos/${repoId}/files`)
          if (!res.ok) return
          const data = await res.json()
          set({ indexedFiles: data.files || [] })
        } catch (err) {
          console.error('Failed to fetch repo files:', err)
        }
      },

      // Ingest a repository
      ingestRepo: async (repoUrl) => {
        set({ appState: 'INDEXING', ingestionProgress: null, indexedFiles: [] })

        try {
          const res = await fetch(`${API_URL}/api/ingest`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ repo_url: repoUrl }),
          })

          if (!res.ok) {
            const errData = await res.json().catch(() => ({}))
            const msg = errData?.detail?.error || errData?.error || `HTTP ${res.status}`
            get().showToast(msg, 'error')
            set({ appState: 'LANDING' })
            return
          }

          const data = await res.json()

          if (data.status === 'already_indexed') {
            const repoData = {
              repo_id: data.repo_id,
              repo_name: data.repo_name,
              repo_url: repoUrl,
              files_indexed: data.files_indexed,
              chunks_created: data.chunks_created,
            }
            set({
              appState: 'CHATTING',
              currentRepo: repoData,
              ingestionProgress: {
                status: 'complete',
                detail: 'Repository already indexed!',
                progress: 1,
                files_indexed: data.files_indexed,
                chunks_created: data.chunks_created,
              },
            })
            get().fetchRepos()
            get().fetchRepoFiles(data.repo_id)
            return
          }

          // Start listening for SSE progress
          const repoId = data.repo_id
          const evtSource = new EventSource(`${API_URL}/api/ingest/status/${repoId}`)

          evtSource.addEventListener('progress', (e) => {
            const progress = JSON.parse(e.data)
            set({ ingestionProgress: progress })

            if (progress.status === 'complete') {
              evtSource.close()
              const repoData = {
                repo_id: repoId,
                repo_name: data.repo_name,
                repo_url: repoUrl,
                files_indexed: progress.files_indexed,
                chunks_created: progress.chunks_created,
              }
              set({
                appState: 'CHATTING',
                currentRepo: repoData,
              })
              get().fetchRepos()
              get().fetchRepoFiles(repoId)
            } else if (progress.status === 'error') {
              evtSource.close()
              get().showToast(progress.detail || 'Ingestion failed', 'error')
              set({ appState: 'LANDING' })
            }
          })

          evtSource.onerror = () => {
            evtSource.close()
          }
        } catch (err) {
          console.error('Ingest failed:', err)
          get().showToast('Failed to connect to backend', 'error')
          set({ appState: 'LANDING' })
        }
      },

      // Send a chat message
      sendMessage: async (message) => {
        const { currentRepo, messages } = get()
        if (!currentRepo) return

        // Add user message
        get().addMessage({ role: 'user', content: message })

        // Add empty assistant message for streaming
        get().addMessage({ role: 'assistant', content: '' })

        // Create abort controller for stream cancellation
        const controller = new AbortController()
        set({ isStreaming: true, abortController: controller })

        try {
          const conversationHistory = messages.map(m => ({
            role: m.role,
            content: m.content,
          }))

          const res = await fetch(`${API_URL}/api/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            signal: controller.signal,
            body: JSON.stringify({
              message,
              repo_id: currentRepo.repo_id,
              conversation_history: conversationHistory,
            }),
          })

          if (!res.ok) {
            const errData = await res.json().catch(() => ({}))
            const msg = errData?.detail?.error || errData?.error || `HTTP ${res.status}`

            if (res.status === 429) {
              const retryAfter = errData?.detail?.retry_after || 60
              get().showToast(`Rate limit hit. Try again in ${retryAfter}s.`, 'error')
            } else {
              get().showToast(msg, 'error')
            }
            get().updateLastMessage('*Error: ' + msg + '*')
            return
          }

          const reader = res.body.getReader()
          const decoder = new TextDecoder()
          let accumulated = ''
          let buffer = ''
          let currentEventType = 'message'

          while (true) {
            const { done, value } = await reader.read()
            if (done) break

            buffer += decoder.decode(value, { stream: true })

            // Parse SSE events from buffer
            const lines = buffer.split('\n')
            buffer = lines.pop() || ''

            for (const line of lines) {
              if (line.startsWith('event: ')) {
                currentEventType = line.slice(7).trim()
              } else if (line.startsWith('data: ')) {
                try {
                  const eventData = JSON.parse(line.slice(6))

                  if (currentEventType === 'token' && eventData.token) {
                    accumulated += eventData.token
                    get().updateLastMessage(accumulated)
                  } else if (currentEventType === 'done' || eventData.status === 'complete') {
                    // Stream complete
                  } else if (currentEventType === 'error' || eventData.error) {
                    accumulated += `\n\n**Error:** ${eventData.error || 'Unknown error'}`
                    get().updateLastMessage(accumulated)
                    get().showToast(eventData.error || 'AI response error', 'error')
                  } else if (currentEventType === 'context') {
                    // Store context metadata on the last assistant message
                    set((state) => {
                      const msgs = [...state.messages]
                      if (msgs.length > 0 && msgs[msgs.length - 1].role === 'assistant') {
                        msgs[msgs.length - 1] = {
                          ...msgs[msgs.length - 1],
                          contextFiles: eventData.files || [],
                          chunksFound: eventData.chunks_found || 0,
                        }
                      }
                      return { messages: msgs }
                    })
                    console.debug('Context retrieved:', eventData)
                  } else if (currentEventType === 'execution') {
                    console.debug('Execution result:', eventData)
                  } else if (eventData.token) {
                    accumulated += eventData.token
                    get().updateLastMessage(accumulated)
                  }
                } catch (parseErr) {
                  // Skip malformed JSON lines silently
                }
                currentEventType = 'message'
              } else if (line === '') {
                currentEventType = 'message'
              }
            }
          }
        } catch (err) {
          if (err.name === 'AbortError') {
            // User cancelled  message already updated by cancelStream
            return
          }
          console.error('Chat error:', err)
          get().showToast('Connection error. Please try again.', 'error')
          get().updateLastMessage('*Sorry, something went wrong. Please try again.*')
        } finally {
          set({ isStreaming: false, abortController: null })
        }
      },

      // Cancel the active streaming response
      cancelStream: () => {
        const { abortController, messages } = get()
        if (abortController) {
          abortController.abort()
          // Append cancellation notice to the last assistant message
          const msgs = [...messages]
          if (msgs.length > 0 && msgs[msgs.length - 1].role === 'assistant') {
            const existing = msgs[msgs.length - 1].content
            msgs[msgs.length - 1] = {
              ...msgs[msgs.length - 1],
              content: existing + (existing ? '\n\n' : '') + '*[Response stopped by user]*',
              cancelled: true,
            }
          }
          set({ isStreaming: false, abortController: null, messages: msgs })
        }
      },

      // Execute code
      executeCode: async (code, language) => {
        try {
          const res = await fetch(`${API_URL}/api/execute`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ code, language }),
          })
          return await res.json()
        } catch (err) {
          console.error('Execute failed:', err)
          return { stdout: '', stderr: 'Execution failed', exit_code: 1, execution_time_ms: 0 }
        }
      },

      // Delete a repo
      deleteRepo: async (repoId) => {
        try {
          await fetch(`${API_URL}/api/repos/${repoId}`, { method: 'DELETE' })
          get().fetchRepos()
          get().showToast('Repository deleted successfully', 'success')

          const { currentRepo } = get()
          if (currentRepo?.repo_id === repoId) {
            set({ currentRepo: null, messages: [], appState: 'LANDING', indexedFiles: [] })
          }
        } catch (err) {
          console.error('Delete failed:', err)
          get().showToast('Failed to delete repository', 'error')
        }
      },

      // Re-index an existing repo (delete + re-ingest)
      reindexRepo: async (repoId, repoUrl) => {
        try {
          await fetch(`${API_URL}/api/repos/${repoId}`, { method: 'DELETE' })
          get().fetchRepos()
        } catch (err) {
          console.error('Pre-delete for reindex failed:', err)
        }
        await get().ingestRepo(repoUrl)
      },

      // Load a previously indexed repo
      loadRepo: async (repo) => {
        set({
          currentRepo: repo,
          messages: [],
          appState: 'CHATTING',
          isLoadingRepo: true,
          indexedFiles: [],
        })
        await get().fetchRepoFiles(repo.repo_id)
        set({ isLoadingRepo: false })
      },

      // Start new session
      newSession: () => {
        set({
          currentRepo: null,
          messages: [],
          appState: 'LANDING',
          ingestionProgress: null,
          indexedFiles: [],
          isLoadingRepo: false,
        })
      },
    }),
    {
      name: 'devmind-session',
      storage: createJSONStorage(() => localStorage),
      // Only persist essential session data  never persist transient/stale state
      partialize: (state) => ({
        messages: state.messages.slice(-50),   // keep last 50 messages
        currentRepo: state.currentRepo,
        // Never persist INDEXING  if they refreshed mid-index, send back to LANDING
        appState: state.appState === 'INDEXING' ? 'LANDING' : state.appState,
        sidebarOpen: state.sidebarOpen,
        // Do NOT persist: isStreaming, abortController, ingestionProgress,
        //                 indexedFiles (re-fetched on load), toasts, isLoadingRepo
      }),
    }
  )
)

export default useStore

