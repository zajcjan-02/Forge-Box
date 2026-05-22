import { BackendStatus } from "../components/backend-status";
import { fetchSystemInfo } from "../lib/api";

export default async function HomePage() {
  const systemInfo = await fetchSystemInfo();

  return (
    <main>
      <section>
        <h1>ForgeBox</h1>
        <p>Stage 0 Infrastructure Shell</p>
        <p>This is the initial infrastructure shell for ForgeBox.</p>
        <BackendStatus systemInfo={systemInfo} />
      </section>
    </main>
  );
}

