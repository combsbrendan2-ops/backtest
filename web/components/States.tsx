/** Shared loading and error states. */
export function Skeleton({ height = 320 }: { height?: number }) {
  return <div className="skeleton" style={{ height }} aria-label="Loading" />;
}

export function ErrorNotice({ message }: { message: string }) {
  const apiDown = /fetch|ECONNREFUSED|500|502|503|504/i.test(message);
  return (
    <div className="notice" role="alert">
      <strong>Couldn&apos;t load this data.</strong>{" "}
      {apiDown ? "The Python API may not be running. Start everything with ./start.sh." : message}
    </div>
  );
}
