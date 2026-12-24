import { useState } from 'react';
import { useForm, Controller } from 'react-hook-form';
import {
  UserPlusIcon,
  PencilSquareIcon,
  ArrowPathIcon,
  CheckCircleIcon,
  XCircleIcon,
} from '@heroicons/react/24/outline';
import { cn } from '@/lib/utils';
import { useAuth } from '@/contexts/AuthContext';
import {
  ACCESS_PROFILE_LABELS,
  CAPABILITY_LABELS,
  can,
  profileCapabilities,
  type AccessProfile,
  type Capability,
} from '@/lib/permissions';
import {
  useTeamMembers,
  useDepartments,
  useJobRoles,
  useInviteMember,
  useUpdateMember,
  useToggleMemberActive,
} from '../hooks/useTeam';
import type {
  TeamMember,
  InviteMemberPayload,
  UpdateMemberPayload,
  InviteResponse,
} from '../types/user.types';
import { USER_ROLE_LABELS } from '../types/user.types';

// ── Access summary ────────────────────────────────────────────────────────────
function AccessSummary({ member }: { member: TeamMember }) {
  const profile = member.access_profile
    ? ACCESS_PROFILE_LABELS[member.access_profile]
    : USER_ROLE_LABELS[member.role] ?? member.role;
  return (
    <div>
      <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-accent-100 text-accent-800">{profile}</span>
      {member.extra_capabilities.length > 0 && (
        <p className="mt-1 text-xs text-slate-500" title={member.extra_capabilities.map((c) => CAPABILITY_LABELS[c] ?? c).join('\n')}>
          + {member.extra_capabilities.length} extra permission{member.extra_capabilities.length !== 1 ? 's' : ''}
        </p>
      )}
    </div>
  );
}

function Avatar({ member }: { member: TeamMember }) {
  const initials = `${member.first_name?.[0] ?? ''}${member.last_name?.[0] ?? ''}`.toUpperCase() || member.email[0].toUpperCase();
  return (
    <div className={cn(
      'w-9 h-9 rounded-full flex items-center justify-center text-sm font-semibold shrink-0',
      member.is_active ? 'bg-primary-100 text-primary-700' : 'bg-slate-100 text-slate-400',
    )}>
      {initials}
    </div>
  );
}

// ── Invite / Edit Modal ───────────────────────────────────────────────────────
interface MemberFormValues {
  email: string;
  first_name: string;
  last_name: string;
  access_profile: AccessProfile;
  extra_capabilities: Capability[];
  job_role: string;
  job_role_effective_from: string;
  job_title: string;
  phone: string;
  department: string;
}

interface MemberModalProps {
  mode: 'invite' | 'edit';
  member?: TeamMember;
  onClose: () => void;
}

function MemberModal({ mode, member, onClose }: MemberModalProps) {
  const { data: departments = [] } = useDepartments();
  const { data: jobRoles = [] } = useJobRoles();
  const invite = useInviteMember();
  const update = useUpdateMember(member?.id ?? '');
  const [createdMember, setCreatedMember] = useState<InviteResponse | null>(null);

  const { register, handleSubmit, control, watch, formState: { errors } } = useForm<MemberFormValues>({
    defaultValues: {
      email: '',
      first_name: member?.first_name ?? '',
      last_name: member?.last_name ?? '',
      access_profile: member?.access_profile || 'staff',
      extra_capabilities: member?.extra_capabilities ?? [],
      job_role: member?.job_role?.id ?? '',
      job_role_effective_from: '',
      job_title: member?.job_title ?? '',
      phone: member?.phone ?? '',
      department: member?.department ?? '',
    },
  });

  const profile = watch('access_profile');
  const jobRole = watch('job_role');
  const covered = profileCapabilities(profile);
  const extraOptions = (Object.keys(CAPABILITY_LABELS) as Capability[]).filter((c) => !covered.has(c));

  function accessFields(values: MemberFormValues) {
    const jobRoleChanged = values.job_role !== (member?.job_role?.id ?? '');
    return {
      access_profile: values.access_profile,
      extra_capabilities: values.extra_capabilities.filter((c) => !profileCapabilities(values.access_profile).has(c)),
      ...(jobRoleChanged && {
        job_role: values.job_role || null,
        ...(values.job_role_effective_from && { job_role_effective_from: values.job_role_effective_from }),
      }),
    };
  }

  function onSubmit(values: MemberFormValues) {
    if (mode === 'invite') {
      const payload: InviteMemberPayload = {
        email: values.email,
        first_name: values.first_name,
        last_name: values.last_name,
        ...accessFields(values),
        job_title: values.job_title,
        phone: values.phone,
        department: values.department || null,
      };
      invite.mutate(payload, {
        onSuccess: (data) => setCreatedMember(data),
      });
    } else {
      const payload: UpdateMemberPayload = {
        first_name: values.first_name,
        last_name: values.last_name,
        ...accessFields(values),
        job_title: values.job_title,
        phone: values.phone,
        department: values.department || null,
      };
      update.mutate(payload, { onSuccess: onClose });
    }
  }

  const isPending = invite.isPending || update.isPending;

  // ── Success screen after invite ──────────────────────────────────────────
  if (createdMember) {
    return (
      <div className="p-6 text-center space-y-4">
        <CheckCircleIcon className="w-12 h-12 text-emerald-500 mx-auto" />
        <h3 className="font-semibold text-slate-800">Member invited!</h3>
        <p className="text-sm text-slate-600">
          {createdMember.email_sent ? 'An email' : 'The email could not be sent, so no message'} went to <strong>{createdMember.email}</strong> with a link to set a password.
          If it doesn&rsquo;t arrive, share this one-time link (valid 3 days):
        </p>
        <input readOnly aria-label="Set-password link" value={createdMember.invite_link} onFocus={(e) => e.target.select()}
               className="w-full rounded-md border border-divider bg-slate-100 px-3 py-2 font-mono text-xs text-slate-800" />
        <button
          onClick={onClose}
          className="w-full mt-2 py-2 bg-primary-600 text-white rounded-xl text-sm font-medium hover:bg-primary-700"
        >
          Done
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="p-6 space-y-4">
      <h3 className="font-semibold text-slate-800">
        {mode === 'invite' ? 'Invite team member' : 'Edit member'}
      </h3>

      {mode === 'invite' && (
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Email *</label>
          <input
            {...register('email', { required: 'Required' })}
            type="email"
            className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
          />
          {errors.email && <p className="text-xs text-red-500 mt-1">{errors.email.message}</p>}
        </div>
      )}

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">First name *</label>
          <input
            {...register('first_name', { required: 'Required' })}
            className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
          />
          {errors.first_name && <p className="text-xs text-red-500 mt-1">{errors.first_name.message}</p>}
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Last name *</label>
          <input
            {...register('last_name', { required: 'Required' })}
            className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
          />
        </div>
      </div>

      <div>
        <label className="block text-xs font-medium text-slate-600 mb-1">Access profile *</label>
        <Controller
          name="access_profile"
          control={control}
          render={({ field }) => (
            <select
              {...field}
              className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
            >
              {Object.entries(ACCESS_PROFILE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          )}
        />
        <p className="text-xs text-slate-500 mt-1">
          What the member can do in the app. Separate from their job role.
        </p>
      </div>

      {extraOptions.length > 0 && (
        <fieldset>
          <legend className="block text-xs font-medium text-slate-600 mb-1">Extra permissions</legend>
          <Controller
            name="extra_capabilities"
            control={control}
            render={({ field }) => (
              <div className="space-y-1">
                {extraOptions.map((cap) => (
                  <label key={cap} className="flex items-start gap-2 text-sm text-slate-700">
                    <input
                      type="checkbox"
                      className="mt-0.5"
                      checked={field.value.includes(cap)}
                      onChange={(e) =>
                        field.onChange(
                          e.target.checked ? [...field.value, cap] : field.value.filter((c) => c !== cap),
                        )
                      }
                    />
                    {CAPABILITY_LABELS[cap]}
                  </label>
                ))}
              </div>
            )}
          />
        </fieldset>
      )}

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Job role</label>
          <Controller
            name="job_role"
            control={control}
            render={({ field }) => (
              <select
                {...field}
                className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
              >
                <option value="">— None —</option>
                {jobRoles.filter((r) => r.is_active || r.id === field.value).map((r) => (
                  <option key={r.id} value={r.id}>{r.name}</option>
                ))}
              </select>
            )}
          />
        </div>
        {jobRole !== (member?.job_role?.id ?? '') && (
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Job role from</label>
            <input
              {...register('job_role_effective_from')}
              type="date"
              className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
            />
            <p className="text-xs text-slate-500 mt-1">Blank means today.</p>
          </div>
        )}
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Job title</label>
          <input
            {...register('job_title')}
            className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Phone</label>
          <input
            {...register('phone')}
            className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
          />
        </div>
      </div>

      <div>
        <label className="block text-xs font-medium text-slate-600 mb-1">Department</label>
        <Controller
          name="department"
          control={control}
          render={({ field }) => (
            <select
              {...field}
              className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
            >
              <option value="">— None —</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>{d.name}</option>
              ))}
            </select>
          )}
        />
      </div>

      {(invite.isError || update.isError) && (
        <p className="text-xs text-red-500">{errorMessage(invite.error ?? update.error)}</p>
      )}

      <div className="flex gap-3 pt-2">
        <button
          type="button"
          onClick={onClose}
          className="flex-1 py-2 border border-slate-200 rounded-xl text-sm font-medium text-slate-600 hover:bg-slate-50"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={isPending}
          className="flex-1 py-2 bg-primary-600 text-white rounded-xl text-sm font-medium hover:bg-primary-700 disabled:opacity-50"
        >
          {isPending ? 'Saving…' : mode === 'invite' ? 'Send invite' : 'Save changes'}
        </button>
      </div>
    </form>
  );
}

function errorMessage(error: unknown): string {
  const data = (error as { response?: { data?: Record<string, unknown> } } | null)?.response?.data;
  if (data && typeof data === 'object') {
    const first = Object.values(data)[0];
    if (Array.isArray(first) && typeof first[0] === 'string') return first[0];
    if (typeof first === 'string') return first;
  }
  return 'Something went wrong. Please try again.';
}

// ── Dialog wrapper ────────────────────────────────────────────────────────────
function Modal({ children, onClose }: { children: React.ReactNode; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-md relative max-h-[90vh] overflow-y-auto">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 text-slate-400 hover:text-slate-600"
          aria-label="Close"
        >
          <XCircleIcon className="w-5 h-5" />
        </button>
        {children}
      </div>
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────
export default function TeamPage() {
  const { user } = useAuth();
  const isAdmin = can.administerMembers(user);

  const { data: members = [], isLoading } = useTeamMembers();
  const toggleActive = useToggleMemberActive();

  const [modal, setModal] = useState<
    | { type: 'invite' }
    | { type: 'edit'; member: TeamMember }
    | null
  >(null);

  const activeCount = members.filter((m) => m.is_active).length;

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold text-slate-800">Team</h2>
          <p className="text-sm text-slate-500 mt-0.5">
            {activeCount} active member{activeCount !== 1 ? 's' : ''}
            {members.length > activeCount && ` · ${members.length - activeCount} inactive`}
          </p>
        </div>
        {isAdmin && (
          <button
            onClick={() => setModal({ type: 'invite' })}
            className="flex items-center gap-2 px-4 py-2 bg-primary-600 text-white rounded-xl text-sm font-medium hover:bg-primary-700"
          >
            <UserPlusIcon className="w-4 h-4" />
            Invite member
          </button>
        )}
      </div>

      {/* Members table */}
      <div className="bg-white rounded-2xl border border-slate-100 overflow-hidden">
        {isLoading ? (
          <div className="py-16 text-center text-sm text-slate-400">Loading…</div>
        ) : members.length === 0 ? (
          <div className="py-16 text-center text-sm text-slate-400">No team members yet.</div>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/60">
                <th className="text-left px-5 py-3 font-medium text-slate-500 text-xs">Member</th>
                <th className="text-left px-5 py-3 font-medium text-slate-500 text-xs">Access</th>
                <th className="text-left px-5 py-3 font-medium text-slate-500 text-xs">Department</th>
                <th className="text-left px-5 py-3 font-medium text-slate-500 text-xs">Status</th>
                {isAdmin && <th className="px-5 py-3" />}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {members.map((m) => (
                <tr key={m.id} className={cn('hover:bg-slate-50/50 transition-colors', !m.is_active && 'opacity-60')}>
                  <td className="px-5 py-3">
                    <div className="flex items-center gap-3">
                      <Avatar member={m} />
                      <div>
                        <p className="font-medium text-slate-800">{m.full_name}</p>
                        <p className="text-xs text-slate-400">{m.email}</p>
                        {(m.job_role || m.job_title) && (
                          <p className="text-xs text-slate-400">
                            {[m.job_role?.name, m.job_title].filter(Boolean).join(' · ')}
                          </p>
                        )}
                      </div>
                    </div>
                  </td>
                  <td className="px-5 py-3">
                    <AccessSummary member={m} />
                  </td>
                  <td className="px-5 py-3 text-slate-500">
                    {m.department_name ?? <span className="text-slate-300">—</span>}
                  </td>
                  <td className="px-5 py-3">
                    {m.is_active ? (
                      <span className="flex items-center gap-1 text-emerald-600 text-xs font-medium">
                        <CheckCircleIcon className="w-3.5 h-3.5" /> Active
                      </span>
                    ) : (
                      <span className="flex items-center gap-1 text-slate-400 text-xs font-medium">
                        <XCircleIcon className="w-3.5 h-3.5" /> Inactive
                      </span>
                    )}
                  </td>
                  {isAdmin && (
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-1 justify-end">
                        <button
                          onClick={() => setModal({ type: 'edit', member: m })}
                          className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
                          title="Edit"
                        >
                          <PencilSquareIcon className="w-4 h-4" />
                        </button>
                        {m.id !== user?.id && (
                          <button
                            onClick={() => toggleActive.mutate(m.id)}
                            disabled={toggleActive.isPending}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 disabled:opacity-40"
                            title={m.is_active ? 'Deactivate' : 'Reactivate'}
                          >
                            <ArrowPathIcon className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Modal */}
      {modal && (
        <Modal onClose={() => setModal(null)}>
          {modal.type === 'invite' ? (
            <MemberModal mode="invite" onClose={() => setModal(null)} />
          ) : (
            <MemberModal mode="edit" member={modal.member} onClose={() => setModal(null)} />
          )}
        </Modal>
      )}
    </div>
  );
}
