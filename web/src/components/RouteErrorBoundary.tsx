import { Banner, Button, Stack, Typography } from "@adsk/weave-shadcn";
import { Component, type ErrorInfo, type ReactNode } from "react";
import { Link } from "react-router-dom";

type Props = { children: ReactNode };
type State = { error: Error | null };

export default class RouteErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Route error", error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <Stack gap="md" className="max-w-lg p-4">
          <Typography variant="heading" as="h1">Page error</Typography>
          <Banner variant="error">
            <Stack gap="xs">
              <Typography variant="heading" as="p">This page crashed</Typography>
              <Typography variant="body">{this.state.error.message}</Typography>
            </Stack>
          </Banner>
          <Button variant="outline" onClick={() => this.setState({ error: null })}>Try again</Button>
          <Button variant="ghost" asChild>
            <Link to="/">Back to Overview</Link>
          </Button>
        </Stack>
      );
    }
    return this.props.children;
  }
}
