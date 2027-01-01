import { Component, type ReactNode } from 'react';

/** Keeps one broken screen from blanking the whole app. */
export default class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="max-w-md mx-auto py-24 px-6 text-center">
        <h1 className="text-2xl">This screen stopped working</h1>
        <p className="text-muted mt-2 mb-6">Your data is safe. Reloading the page usually fixes it.</p>
        <button type="button" className="btn btn-primary" onClick={() => window.location.reload()}>
          Reload
        </button>
      </div>
    );
  }
}
