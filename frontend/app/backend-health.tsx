"use client";

import { useEffect, useState } from "react";

type HealthState = "checking" | "ok" | "unreachable";

export default function BackendHealth() {
  const [health, setHealth] = useState<HealthState>("checking");

  useEffect(() => {
    fetch("/api/health", { cache: "no-store" })
      .then((response) => setHealth(response.ok ? "ok" : "unreachable"))
      .catch(() => setHealth("unreachable"));
  }, []);

  return <p>Backend health: {health}</p>;
}