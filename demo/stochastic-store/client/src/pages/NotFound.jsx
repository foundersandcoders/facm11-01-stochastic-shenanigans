export default function NotFound({ message = 'That page fell outside the sample space.' }) {
  return (
    <div className="page" data-testid="not-found">
      <header className="page-head">
        <p className="eyebrow">404</p>
        <h1 tabIndex={-1}>Outlier detected.</h1>
      </header>
      <p className="muted">{message}</p>
      <a className="btn" href="#/">Return to the mean</a>
    </div>
  );
}

export function ErrorPage({ message = 'Please try again.' }) {
  return (
    <div className="page" data-testid="error-page" role="alert">
      <h1>Something went sideways.</h1>
      <p className="muted">{message}</p>
      <a className="btn" href="#/">Home</a>
    </div>
  );
}
