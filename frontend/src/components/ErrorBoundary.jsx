import { Component } from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'

class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, error: null, errorInfo: null }
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error }
  }

  componentDidCatch(error, errorInfo) {
    this.setState({ errorInfo })
    console.error('DevMind ErrorBoundary caught:', error, errorInfo)
  }

  handleReload = () => {
    // Clear persisted state that might be causing the error
    try {
      localStorage.removeItem('devmind-session')
    } catch (_) {}
    window.location.reload()
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="h-screen w-screen flex items-center justify-center bg-navy-900 p-8">
          <div className="glass-card p-10 max-w-lg w-full text-center animate-fade-in">
            {/* Icon */}
            <div className="w-16 h-16 rounded-2xl bg-red-500/10 border border-red-500/20 flex items-center justify-center mx-auto mb-6">
              <AlertTriangle className="w-8 h-8 text-red-400" />
            </div>

            {/* Heading */}
            <h1 className="text-xl font-bold text-white mb-2">
              Something went wrong
            </h1>
            <p className="text-sm text-white/50 mb-6 leading-relaxed">
              DevMind encountered an unexpected error. Your session data has been preserved
               reload to continue.
            </p>

            {/* Error details */}
            {this.state.error && (
              <div className="bg-black/30 border border-white/[0.06] rounded-xl p-4 mb-6 text-left">
                <p className="text-xs font-mono text-red-400/80 break-all">
                  {this.state.error.toString()}
                </p>
              </div>
            )}

            {/* Reload button */}
            <button
              onClick={this.handleReload}
              className="btn-gradient flex items-center gap-2 mx-auto px-6 py-3"
            >
              <RefreshCw className="w-4 h-4" />
              Reload DevMind
            </button>
          </div>
        </div>
      )
    }

    return this.props.children
  }
}

export default ErrorBoundary

