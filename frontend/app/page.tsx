import BackendHealth from "./backend-health";

export const dynamic = "force-dynamic";

export default function Home() {
  return (
    <main>
      <h1>SQL Analyst</h1>
      <BackendHealth />
    </main>
  );
}
