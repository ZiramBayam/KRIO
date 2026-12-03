export function BrandMark({ size = 30 }: { size?: number }) {
  return (
    <span className="brand-icon" aria-hidden="true">
      <svg viewBox="0 0 36 36" width={size} height={size} fill="none">
        <path
          d="M18 3.5L30.5 10.75V25.25L18 32.5L5.5 25.25V10.75L18 3.5Z"
          stroke="currentColor"
          strokeWidth="2.1"
          strokeLinejoin="round"
        />
        <path
          d="M13.5 11.5V24.5M13.5 18L23.5 11.8M13.5 18L23.5 24.2"
          stroke="currentColor"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="13.5" cy="18" r="2.2" fill="var(--color-accent)" />
      </svg>
    </span>
  );
}
