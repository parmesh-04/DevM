import { Brain, Home } from 'lucide-react'
import useStore from '../store/useStore'

function NotFound() {
  const { newSession } = useStore()

  return (
    <div className="flex-1 flex items-center justify-center p-8 relative z-10">
      <div className="text-center animate-fade-in max-w-md">
        {/* Large 404 */}
        <div className="text-[8rem] font-black leading-none mb-4 gradient-text select-none">
          404
        </div>

        {/* Brain icon */}
        <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-accent-indigo/10 to-accent-cyan/10 border border-white/[0.06] flex items-center justify-center mx-auto mb-6">
          <Brain className="w-8 h-8 text-accent-indigo/40" />
        </div>

        <h2 className="text-xl font-semibold text-white/80 mb-2">
          Page not found
        </h2>
        <p className="text-sm text-white/40 mb-8 leading-relaxed">
          The page you're looking for doesn't exist. Head back to the main interface and start exploring a codebase.
        </p>

        <button
          onClick={newSession}
          className="btn-gradient flex items-center gap-2 mx-auto px-6 py-3"
        >
          <Home className="w-4 h-4" />
          Go back to DevMind
        </button>
      </div>
    </div>
  )
}

export default NotFound
