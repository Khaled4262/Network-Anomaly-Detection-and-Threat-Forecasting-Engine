// A share drawn as 100 squares, so "22 of 100" is something you can see.
export default function Hundred({ share, title, result, tone }) {
  const filled = Math.round(share * 100);
  return (
    <div className="hundred">
      <h3>{title}</h3>
      <div className={`squares squares--${tone}`} aria-hidden="true">
        {Array.from({ length: 100 }, (_, i) => <span key={i} className={i < filled ? "on" : undefined} />)}
      </div>
      <p>
        <strong>{filled} of 100</strong> {result}
      </p>
    </div>
  );
}
