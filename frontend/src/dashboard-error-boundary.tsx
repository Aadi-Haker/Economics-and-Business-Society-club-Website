import { Component, type ErrorInfo, type ReactNode } from 'react';

type Props = {
  children: ReactNode;
  label: string;
  onReturn?: () => void;
};

type State = { error: Error | null; retryKey: number };

export class DashboardErrorBoundary extends Component<Props, State> {
  state: State = { error: null, retryKey: 0 };

  static getDerivedStateFromError(error: Error): Partial<State> {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(`${this.props.label} rendering failed`, error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return <section className="dashboard-error-boundary" role="alert">
        <h2>{this.props.label} could not be rendered</h2>
        <p>An unexpected display error occurred. Retry, or return to the CCRC administration workspace.</p>
        <div>
          <button type="button" onClick={() => this.setState(state => ({ error: null, retryKey: state.retryKey + 1 }))}>Retry dashboard</button>
          {this.props.onReturn && <button type="button" onClick={this.props.onReturn}>Return to CCRC administration</button>}
        </div>
      </section>;
    }

    return <div key={this.state.retryKey}>{this.props.children}</div>;
  }
}