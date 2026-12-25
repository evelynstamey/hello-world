// The page's only knowledge of what the Publisher ships.

export type Letter = {
  position: number;
  character: string;
  drawing: string;
  provenance: {
    order: number;
    supplier: string;
    orderAttempts: number;
    qaRejections: number;
    supplierRounds: number;
    seconds: number;
  };
};

export type Greeting = { text: string; words: Letter[][] };

// In production the data is another site (ADR 0013). Locally it is beside the page.
const DATA: string =
  import.meta.env.VITE_DATA_URL ?? `${import.meta.env.BASE_URL}data`;

export async function loadGreeting(): Promise<Greeting> {
  const response = await fetch(`${DATA}/greeting.json`, { cache: "no-cache" });
  if (!response.ok)
    throw new Error(`The Greeting is missing (${response.status})`);
  const { greeting, letters }: { greeting: string; letters: Letter[] } =
    await response.json();

  const remaining = letters.map((letter) => ({
    ...letter,
    drawing: `${DATA}/${letter.drawing}`,
  }));
  const words = greeting.trim().split(/\s+/);
  return {
    text: greeting,
    words: words.map((word) => remaining.splice(0, [...word].length)),
  };
}
