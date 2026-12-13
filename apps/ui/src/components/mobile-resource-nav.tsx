import { toast } from "sonner";
import { CardNav } from "./card-nav";

export function MobileResourceNav() {
  return (
    <CardNav
      className="sm:hidden"
      items={[
        {
          label: "Docs",
          description: "Coming soon",
          muted: true,
          onSelect: () => toast("Docs will be available soon"),
        },
        {
          label: "PyPI",
          href: "https://pypi.org/project/audioreconstructor/",
          description: "Install the CLI",
        },
      ]}
    />
  );
}
