/** The outline keeps the dark tile visible on a dark background. */
export const Logo = ({ size }: { size: number }) => (
  <img
    src="/icon.svg"
    alt=""
    width={size}
    height={size}
    className="shrink-0 rounded-[23%] shadow-[0_0_0_1px_var(--logo-edge)]"
  />
);
