import React from 'react';

export interface ExtensionScreenContext {
  serverUuid?: string;
  config: Record<string, unknown>;
}

export interface ExtensionRegistry {
  config: Record<string, unknown>;
  screens: {
    register: (id: string, component: React.ComponentType<ExtensionScreenContext>) => void;
  };
  slots: {
    register: (slotName: string, component: React.ComponentType<ExtensionScreenContext>) => void;
  };
}

export interface PterodactylExtensionDefinition {
  setup: (registry: ExtensionRegistry) => void;
}

export interface ServerContextData {
  uuid: string;
  id?: string;
  name: string;
  status?: string | null;
  eggId?: number;
  nestId?: number;
  limits?: {
    memory?: number;
    disk?: number;
    cpu?: number;
  };
}

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost';
  size?: 'sm' | 'md' | 'lg';
  loading?: boolean;
  children: React.ReactNode;
}

interface GlobalSdkBridge {
  definePterodactylExtension?: (def: PterodactylExtensionDefinition) => PterodactylExtensionDefinition;
  useServer?: () => ServerContextData;
  useExtensionConfig?: <T = Record<string, unknown>>() => T;
  usePermissions?: (permissions: string[]) => boolean[];
  usePermission?: (permission: string) => boolean;
  toast?: {
    success: (message: string) => void;
    error: (message: string) => void;
    info: (message: string) => void;
    warning: (message: string) => void;
  };
  Button?: React.ComponentType<ButtonProps>;
}

function getHostSdk(): GlobalSdkBridge | undefined {
  return (globalThis as unknown as { __PTERODACTYL_SDK__?: GlobalSdkBridge }).__PTERODACTYL_SDK__;
}

export function definePterodactylExtension(
  definition: PterodactylExtensionDefinition
): PterodactylExtensionDefinition {
  const host = getHostSdk();
  if (host?.definePterodactylExtension) {
    return host.definePterodactylExtension(definition);
  }
  return definition;
}

export function useServer(): ServerContextData {
  const host = getHostSdk();
  if (host?.useServer) {
    return host.useServer();
  }

  const match =
    typeof window !== 'undefined'
      ? window.location.pathname.match(/\/server\/([a-zA-Z0-9-]+)/)
      : null;

  return {
    uuid: match?.[1] ?? '00000000-0000-0000-0000-000000000000',
    name: 'Minecraft Server',
    status: 'offline',
  };
}

export function useExtensionConfig<T = Record<string, unknown>>(): T {
  const host = getHostSdk();
  if (host?.useExtensionConfig) {
    return host.useExtensionConfig<T>();
  }
  return {} as T;
}

export function usePermissions(permissions: string[]): boolean[] {
  const host = getHostSdk();
  if (host?.usePermissions) {
    return host.usePermissions(permissions);
  }
  return permissions.map(() => true);
}

export function usePermission(permission: string): boolean {
  const host = getHostSdk();
  if (host?.usePermission) {
    return host.usePermission(permission);
  }
  return true;
}

export const toast = {
  success(message: string): void {
    const host = getHostSdk();
    if (host?.toast?.success) {
      host.toast.success(message);
      return;
    }
    console.info('[Pterounpacker]', message);
  },
  error(message: string): void {
    const host = getHostSdk();
    if (host?.toast?.error) {
      host.toast.error(message);
      return;
    }
    console.error('[Pterounpacker]', message);
  },
  info(message: string): void {
    const host = getHostSdk();
    if (host?.toast?.info) {
      host.toast.info(message);
      return;
    }
    console.info('[Pterounpacker]', message);
  },
  warning(message: string): void {
    const host = getHostSdk();
    if (host?.toast?.warning) {
      host.toast.warning(message);
      return;
    }
    console.warn('[Pterounpacker]', message);
  },
};

export function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled,
  className = '',
  children,
  ...rest
}: ButtonProps): React.JSX.Element {
  const host = getHostSdk();
  if (host?.Button) {
    return React.createElement(host.Button, {
      variant,
      size,
      loading,
      disabled,
      className,
      children,
      ...rest,
    });
  }

  const variantClasses: Record<NonNullable<ButtonProps['variant']>, string> = {
    primary: 'bg-indigo-600 hover:bg-indigo-500 text-white border-transparent',
    secondary: 'bg-slate-700 hover:bg-slate-600 text-slate-100 border-slate-600',
    danger: 'bg-rose-600 hover:bg-rose-500 text-white border-transparent',
    ghost: 'bg-transparent hover:bg-slate-800 text-slate-300 border-slate-700',
  };

  const sizeClasses: Record<NonNullable<ButtonProps['size']>, string> = {
    sm: 'px-2.5 py-1.5 text-xs',
    md: 'px-4 py-2 text-sm',
    lg: 'px-5 py-2.5 text-base',
  };

  return React.createElement(
    'button',
    {
      type: rest.type ?? 'button',
      disabled: Boolean(disabled || loading),
      className: [
        'inline-flex items-center justify-center gap-2 rounded-md border font-medium transition-colors',
        'disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer',
        variantClasses[variant],
        sizeClasses[size],
        className,
      ].join(' '),
      ...rest,
    },
    loading ? React.createElement('span', { className: 'animate-pulse' }, '...') : null,
    children
  );
}
