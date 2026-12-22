import { StrictMode, use, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { loadGreeting, type Letter } from "./greeting";
import "./page.css";

const greeting = loadGreeting();

function Page() {
  const { text, words } = use(greeting);
  const [opened, setOpened] = useState<Letter>();
  const dialog = useRef<HTMLDialogElement>(null);

  const open = (letter: Letter) => {
    setOpened(letter);
    dialog.current?.showModal();
  };

  return (
    <main>
      <h1 aria-label={text}>
        {words.map((word, index) => (
          <span className="word" key={index}>
            {word.map((letter) => (
              <button
                key={letter.position}
                onClick={() => open(letter)}
                aria-label={`How the ${letter.character} was made`}
              >
                <img src={letter.drawing} alt="" />
              </button>
            ))}
          </span>
        ))}
      </h1>
      <dialog ref={dialog} aria-label="Provenance Record">
        {opened && <ProvenanceRecord letter={opened} />}
        <form method="dialog">
          <button>Close</button>
        </form>
      </dialog>
    </main>
  );
}

function ProvenanceRecord({
  letter: { character, provenance },
}: {
  letter: Letter;
}) {
  const facts = {
    Supplier: provenance.supplier,
    Order: provenance.order,
    "Order Attempts": provenance.orderAttempts,
    "QA rejections": provenance.qaRejections,
    "Supplier Rounds": provenance.supplierRounds,
    Seconds: provenance.seconds,
  };
  return (
    <>
      <h2>Provenance Record: {character}</h2>
      <dl>
        {Object.entries(facts).map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Page />
  </StrictMode>,
);
