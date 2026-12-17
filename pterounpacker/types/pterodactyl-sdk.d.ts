declare module '@pterodactyl/sdk' {
  import type { ComponentType, ReactNode } from 'react';

  export interface ExtensionScreenContext {
    serverUuid?: string;
    config: Record<string, unknown>;
  }

  export interface ExtensionRegistry {
    config: Record<string, unknown>;
    screens: {
      register: (id: string, component: ComponentType<ExtensionScreenContext>) => void;
    };
    slots: {
      register: (slotName: string, component: ComponentType<ExtensionScreenContext>) => void;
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

  export function definePterodactylExtension(
    definition: PterodactylExtensionDefinition
  ): PterodactylExtensionDefinition;

  export function useServer(): ServerContextData;
  export function useExtensionConfig<T = Record<string, unknown>>(): T;
  export function usePermissions(permissions: string[]): boolean[];
  export function usePermission(permission: string): boolean;

  export const toast: {
    success: (message: string) => void;
    error: (message: string) => void;
    info: (message: string) => void;
    warning: (message: string) => void;
  };

  export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
    variant?: 'primary' | 'secondary' | 'danger' | 'ghost';
    size?: 'sm' | 'md' | 'lg';
    loading?: boolean;
    children: ReactNode;
  }

  export function Button(props: ButtonProps): React.JSX.Element;
}
