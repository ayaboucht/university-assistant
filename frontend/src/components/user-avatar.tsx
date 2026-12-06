import { displayName, initials } from "@/lib/auth-shared";

type AvatarSize = "sm" | "md" | "lg";

const SIZE_CLASSES: Record<AvatarSize, string> = {
  sm: "h-9 w-9 text-sm",
  md: "h-12 w-12 text-base",
  lg: "h-20 w-20 text-2xl",
};

interface UserAvatarProps {
  email: string;
  size?: AvatarSize;
}

export function UserAvatar({ email, size = "sm" }: UserAvatarProps) {
  const letters = initials(displayName(email));

  return (
    <span
      aria-hidden="true"
      data-surface="tile"
      className={`flex shrink-0 items-center justify-center rounded-full bg-linear-to-br from-emsi to-emsi-dark font-bold text-white ${SIZE_CLASSES[size]}`}
    >
      {letters}
    </span>
  );
}
