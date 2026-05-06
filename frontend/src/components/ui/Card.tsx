import clsx from "clsx";

interface CardProps {
  children: React.ReactNode;
  className?: string;
  hover?: boolean;
  onClick?: () => void;
}

export function Card({ children, className, hover, onClick }: CardProps) {
  return (
    <div
      className={clsx(
        "bg-gray-900 rounded-xl border border-gray-800",
        hover && "hover:border-indigo-500/50 hover:bg-gray-800/80 cursor-pointer transition-colors duration-150",
        onClick && "cursor-pointer",
        className
      )}
      onClick={onClick}
    >
      {children}
    </div>
  );
}

interface CardHeaderProps {
  children: React.ReactNode;
  className?: string;
}

export function CardHeader({ children, className }: CardHeaderProps) {
  return (
    <div className={clsx("px-5 py-4 border-b border-gray-800", className)}>
      {children}
    </div>
  );
}

export function CardBody({ children, className }: CardHeaderProps) {
  return (
    <div className={clsx("px-5 py-4", className)}>
      {children}
    </div>
  );
}
