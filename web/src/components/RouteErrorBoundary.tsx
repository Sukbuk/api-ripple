import { BannerDescription, BannerTitle, Button, Stack, Typography } from "@adsk/weave-shadcn";
import { Component, type ErrorInfo, type ReactNode } from "react";
import { Link } from "react-router-dom";
import DismissibleBanner from "@/components/DismissibleBanner";

type Props = { children: ReactNode };
type State = { error: Error | null; bannerHidden: boolean };

export default class RouteErrorBoundary extends Component<Props, State> {
  state: State = { error: null, bannerHidden: false };

  static getDerivedStateFromError(error: Error): State {
    return { error, bannerHidden: false };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Route error", error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <Stack gap="md" className="max-w-lg p-4">
          <Typography variant="title" as="h1">Page error</Typography>
          {!this.state.bannerHidden ? (
            <DismissibleBanner
              variant="error"
              resetKey={this.state.error.message}
              notifyTitle="This page crashed"
              notifyDescription={this.state.error.message}
              onDismiss={() => this.setState({ bannerHidden: true })}
            >
              <BannerTitle>This page crashed</BannerTitle>
              <BannerDescription>{this.state.error.message}</BannerDescription>
            </DismissibleBanner>
          ) : null}
          <Button variant="outline" onClick={() => this.setState({ error: null, bannerHidden: false })}>
            Try again
          </Button>
          <Button variant="ghost" asChild>
            <Link to="/">Back to Overview</Link>
          </Button>
        </Stack>
      );
    }
    return this.props.children;
  }
}
