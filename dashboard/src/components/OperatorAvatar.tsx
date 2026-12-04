import { UserCircle } from "lucide-react";

export function OperatorAvatar({ url, className }: { url?: string | null; className: string }) {
  if (url) {
    return <img src={url} alt="" className={`${className} shrink-0 rounded-full object-cover`} />;
  }

  return <UserCircle aria-hidden="true" className={`${className} shrink-0`} />;
}
