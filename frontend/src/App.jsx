import { useEffect } from 'react'
import { Menu } from 'lucide-react'
import useStore from './store/useStore'
import ErrorBoundary from './components/ErrorBoundary'
import Sidebar from './components/Sidebar'
import RepoInput from './components/RepoInput'
import IngestionProgress from './components/IngestionProgress'
import ChatInterface from './components/ChatInterface'
import Toast from './components/Toast'

function AppContent() {
  const { appState, sidebarOpen, toggleSidebar, fetchRepos, currentRepo, ingestionProgress } = useStore()

  // Fetch repos list on mount
  useEffect(() => {
    fetchRepos()
  }, [fetchRepos])

  // Dynamic page title based on app state
  useEffect(() => {
    if (appState === 'LANDING') {
      document.title = 'DevMind  Chat with any codebase'
    } else if (appState === 'INDEXING') {
      const repoName = ingestionProgress?.detail || 'repository'
      document.title = `Indexing...  DevMind`
    } else if (appState === 'CHATTING' && currentRepo) {
      document.title = `${currentRepo.repo_name || 'Repository'}  DevMind`
    }
  }, [appState, currentRepo, ingestionProgress])

  return (
    <div className="h-screen w-screen flex overflow-hidden bg-navy-900">
      {/* Mobile sidebar overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/60 z-10 md:hidden"
          onClick={toggleSidebar}
        />
      )}

      {/* Sidebar */}
      <Sidebar />

      {/* Main Content */}
      <main className="flex-1 flex flex-col min-w-0 relative z-10">
        {/* Mobile top bar  shown only on small screens */}
        <div className="flex-shrink-0 flex items-center gap-3 px-4 py-3 border-b border-white/[0.06] md:hidden">
          <button
            onClick={toggleSidebar}
            className="p-2 rounded-lg text-white/50 hover:text-white hover:bg-white/[0.06] transition-colors"
            aria-label="Toggle sidebar"
          >
            <Menu className="w-5 h-5" />
          </button>
          <span className="text-sm font-semibold text-white/70">DevMind</span>
        </div>

        {appState === 'LANDING' && <RepoInput />}
        {appState === 'INDEXING' && <IngestionProgress />}
        {appState === 'CHATTING' && <ChatInterface />}
      </main>

      {/* Toast notifications */}
      <Toast />

      {/* Ambient glow effects */}
      <div className="fixed inset-0 pointer-events-none overflow-hidden z-0">
        <div className="absolute -top-[40%] -left-[20%] w-[60%] h-[60%] rounded-full bg-accent-indigo/[0.03] blur-[120px]" />
        <div className="absolute -bottom-[30%] -right-[15%] w-[50%] h-[50%] rounded-full bg-accent-cyan/[0.02] blur-[100px]" />
      </div>
    </div>
  )
}

function App() {
  return (
    <ErrorBoundary>
      <AppContent />
    </ErrorBoundary>
  )
}

export default App

