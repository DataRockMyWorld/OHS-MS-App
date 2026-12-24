import type { AccessProfile, Capability } from '@/lib/permissions';

export type UserRole =
  | 'super_admin'
  | 'org_admin'
  | 'hse_manager'
  | 'supervisor'
  | 'employee'
  | 'auditor';

export const USER_ROLE_LABELS: Record<UserRole, string> = {
  super_admin: 'Super Admin',
  org_admin: 'Org Admin',
  hse_manager: 'HSE Manager',
  supervisor: 'Supervisor',
  employee: 'Employee',
  auditor: 'Auditor',
};

export interface JobRole {
  id: string;
  name: string;
  code: string;
  is_active: boolean;
}

export interface CurrentJobRole {
  id: string;
  name: string;
  code: string;
  effective_from: string;
}

/** Access fields accepted by invite and update (see backend AccessFieldsMixin). */
export interface AccessPayload {
  access_profile?: AccessProfile;
  extra_capabilities?: Capability[];
  job_role?: string | null;
  job_role_effective_from?: string;
}

export interface Department {
  id: string;
  name: string;
}

export interface TeamMember {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  full_name: string;
  /** Legacy role, derived by the backend from the access settings. */
  role: UserRole;
  access_profile: AccessProfile | '';
  extra_capabilities: Capability[];
  job_role: CurrentJobRole | null;
  job_title: string;
  phone: string;
  department: string | null;       // UUID
  department_name: string | null;
  is_active: boolean;
  date_joined: string;
}

export interface InviteMemberPayload extends AccessPayload {
  email: string;
  first_name: string;
  last_name: string;
  job_title?: string;
  phone?: string;
  department?: string | null;
}

export interface UpdateMemberPayload extends AccessPayload {
  first_name?: string;
  last_name?: string;
  job_title?: string;
  phone?: string;
  department?: string | null;
}

export interface InviteResponse extends TeamMember {
  /** One-time set-password link, for the inviter to share if the email doesn't arrive. */
  invite_link: string;
  email_sent: boolean;
}
