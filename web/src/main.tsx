
import {
  Component,
  StrictMode,
  type ErrorInfo,
  type ReactNode,
} from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import {
  QueryClient,
  QueryClientProvider,
} from '@tanstack/react-query'

import App from './App'

import './styles.css'

type ErrorBoundaryState = {
  error: Error | null
}

/** Display React render errors instead of leaving a blank screen. */
class AppErrorBoundary extends Component<
  { children: ReactNode },
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = {
    error: null,
  }

  static getDerivedStateFromError(
    error: Error,
  ): ErrorBoundaryState {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(
      'Trust Fall failed to render:',
      error,
      info.componentStack,
    )
  }

  render() {
    if (this.state.error) {
      return (
        <main
          style={{
            minHeight: '100vh',
            padding: '48px 24px',
            background: '#D9C3A5',
            color: '#21170F',
            fontFamily: 'system-ui, sans-serif',
          }}
        >
          <div
            style={{
              maxWidth: 860,
              margin: '0 auto',
              padding: 28,
              background: 'rgba(255,248,236,.9)',
              border: '1px solid rgba(33,23,15,.2)',
              borderRadius: 12,
            }}
          >
            <p
              style={{
                marginTop: 0,
                color: '#B64A20',
                fontWeight: 700,
                letterSpacing: '.08em',
                textTransform: 'uppercase',
              }}
            >
              Trust Fall could not render
            </p>

            <h1
              style={{
                margin: '0 0 12px',
                fontSize: 30,
              }}
            >
              A frontend error stopped the page.
            </h1>

            <p style={{ marginBottom: 8 }}>
              Copy the error below and check the browser
              DevTools Console.
            </p>

            <pre
              style={{
                whiteSpace: 'pre-wrap',
                overflowWrap: 'anywhere',
                padding: 16,
                background: '#F3E8D7',
                borderRadius: 8,
                fontSize: 13,
              }}
            >
              {this.state.error.message}
            </pre>

            <p
              style={{
                fontSize: 13,
                opacity: 0.78,
              }}
            >
              The full error details are also logged
              in the Console.
            </p>
          </div>
        </main>
      )
    }

    return this.props.children
  }
}

const rootElement = document.getElementById('root')

if (!rootElement) {
  throw new Error(
    'Trust Fall startup failed: index.html is missing ' +
      'the <div id="root"></div> mount element.',
  )
}

const queryClient = new QueryClient()

createRoot(rootElement).render(
  <StrictMode>
    <AppErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </QueryClientProvider>
    </AppErrorBoundary>
  </StrictMode>,
)
