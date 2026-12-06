import type { Source } from "@/lib/chat-types";

const MOCK_ANSWER =
  "Réponse fictive : le moteur RAG n’est pas encore connecté. " +
  "Quand il le sera, la réponse s’appuiera sur les documents officiels " +
  "et citera ses sources.";

const MOCK_SOURCES: Source[] = [
  {
    document_id: "reglement-demo",
    document_name: "reglement_interieur.pdf",
    page: 12,
    excerpt: "Extrait fictif du document utilisé pour répondre.",
  },
];

const THINKING_DELAY_MS = 600;
const WORD_DELAY_MS = 40;

export interface MockAnswer {
  text: string;
  sources: Source[];
}

interface StreamOptions {
  stream: boolean;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export async function streamMockAnswer(
  onProgress: (partialText: string) => void,
  options: StreamOptions = { stream: true },
): Promise<MockAnswer> {
  await sleep(THINKING_DELAY_MS);

  if (!options.stream) {
    onProgress(MOCK_ANSWER);
    return { text: MOCK_ANSWER, sources: MOCK_SOURCES };
  }

  let partial = "";
  for (const word of MOCK_ANSWER.split(" ")) {
    partial = partial ? `${partial} ${word}` : word;
    onProgress(partial);
    await sleep(WORD_DELAY_MS);
  }
  return { text: MOCK_ANSWER, sources: MOCK_SOURCES };
}
