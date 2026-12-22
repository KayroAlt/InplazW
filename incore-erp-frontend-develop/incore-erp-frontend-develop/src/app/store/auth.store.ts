import { create } from 'zustand';
import { persist } from 'zustand/middleware';

import type { User } from '@/features/admin/usuarios/users.types';
import type { Role } from '@/features/admin/roles/roles.types';
import type { Permission } from '@/features/admin/permisos/permissions.types';

import { alVencerSesion, tokens } from '@/api/session';
import { authApi } from '@/features/auth/auth.api';

interface AuthState {
  user: User | null;
  roles: Role[];
  permissions: Permission[];
  isAuthenticated: boolean;
  /** La sesión se cerró sola: el login lo explica. */
  sesionVencida: boolean;
  sidebarCollapsed: boolean;

  login: (
    username: string,
    password: string,
  ) => Promise<boolean>;

  logout: () => void;

  toggleSidebar: () => void;

  hasPermission: (perm: string) => boolean;

  hasRole: (...roles: Role[]) => boolean;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      roles: [],
      permissions: [],
      isAuthenticated: false,
      sesionVencida: false,
      sidebarCollapsed: false,

      // ============================================================
      // LOGIN REAL CON DJANGO JWT
      // ============================================================
      login: async (username, password) => {
        const response = await authApi.login({
          username,
          password,
        });

        tokens.guardar(response.access, response.refresh);

        // Obtener únicamente el perfil del usuario autenticado
        const profile = await authApi.me();
        // Guardar información de sesión
        set({
          user: profile,
          roles: profile.groups,
          permissions: profile.permissions,
          isAuthenticated: true,
          sesionVencida: false,
        });

        return true;
      },

      // ============================================================
      // LOGOUT
      // ============================================================
      logout: () => {
        tokens.borrar();

        set({
          user: null,
          roles: [],
          permissions: [],
          isAuthenticated: false,
          sesionVencida: false,
        });
      },

      // ============================================================
      // SIDEBAR
      // ============================================================
      toggleSidebar: () =>
        set((state) => ({
          sidebarCollapsed: !state.sidebarCollapsed,
        })),

      // ============================================================
      // PERMISOS
      // ============================================================
      hasPermission: (perm) => {
        const permissions = get().permissions;

        if (permissions.some((permission) => permission.codename === '*')) {
          return true;
        }

        return permissions.some(
          (permission) => permission.codename === perm,
        );
      },

      // ============================================================
      // ROLES
      // ============================================================
      hasRole: (...roles) => {
        const userRoles = get().roles;

        return userRoles.some((userRole) =>
          roles.some((role) => role.id === userRole.id),
        );
      },
    }),
    {
      name: 'insystem-auth',
    },
  ),
);

// Con isAuthenticated en false, la protección de rutas lleva a /login.
alVencerSesion(() => {
  const { isAuthenticated, logout } = useAuthStore.getState();
  if (!isAuthenticated) return;
  logout();
  useAuthStore.setState({ sesionVencida: true });
});
