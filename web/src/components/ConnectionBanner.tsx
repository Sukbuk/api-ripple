import { Banner, BannerDescription, BannerTitle } from "@adsk/weave-shadcn";
import { useJobEventsConnected } from "@/jobs/useActiveJob";

export default function ConnectionBanner() {
  const connected = useJobEventsConnected();
  if (connected) return null;
  return (
    <Banner variant="warning">
      <BannerTitle>Connection interrupted</BannerTitle>
      <BannerDescription>
        Live job updates are reconnecting. Running jobs continue on the server.
      </BannerDescription>
    </Banner>
  );
}
