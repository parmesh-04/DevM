import { create } from 'zustand'
import { persist, createJSONStorage } from 'zustand/middleware'

const useSettings = create(
  persist(
    (set) => ({
      // Response verbosity sent as system prompt modifier
      responseStyle: 'balanced', // 'concise' | 'balanced' | 'detailed'
      setResponseStyle: (style) => set({ responseStyle: style }),

      // Whether code execution is enabled globally
      codeExecutionEnabled: true,
      setCodeExecutionEnabled: (val) => set({ codeExecutionEnabled: val }),

      // Number of RAG chunks to retrieve per query
      retrievalChunks: 8, // 4 | 8 | 16
      setRetrievalChunks: (n) => set({ retrievalChunks: n }),
    }),
    {
      name: 'devmind-settings',
      storage: createJSONStorage(() => localStorage),
    }
  )
)

export default useSettings
