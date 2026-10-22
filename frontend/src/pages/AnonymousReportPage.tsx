/**
 * Public anonymous incident reporting page.
 * No auth, no sidebar — accessible at /report/:orgSlug
 *
 * Only usable when the organization has anonymous reporting switched on
 * (Organization.anonymous_reporting_enabled); the backend answers 404
 * otherwise, and this page shows that reporting is unavailable.
 */
import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import axios from 'axios';
import BrandMark from '@/components/layout/BrandMark';
import Button from '@/components/ui/Button';
import Input from '@/components/ui/Input';
import Select from '@/components/ui/Select';
import Textarea from '@/components/ui/Textarea';

// Values must match backend IncidentType choices.
const INCIDENT_TYPE_LABELS: Record<string, string> = {
  near_miss:           'Near miss',
  unsafe_condition:    'Unsafe condition',
  unsafe_act:          'Unsafe act',
  injury:              'Injury',
  first_aid:           'First aid case',
  property_damage:     'Property damage',
  environmental_spill: 'Environmental spill',
  fire:                'Fire',
  vehicle_incident:    'Vehicle incident',
  other:               'Other',
};

interface FormValues {
  title: string;
  description: string;
  incident_type: string;
  date_of_incident: string;
  location: string;
  immediate_action_taken: string;
  reporter_name: string;
  reporter_contact: string;
}

type Availability = 'checking' | 'available' | 'unavailable' | 'error';

function Frame({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-gps-mobile px-4 py-10">
      <div className="mx-auto w-full max-w-lg space-y-6">
        <div className="flex justify-center">
          <BrandMark className="h-[60px] w-[112px]" />
        </div>
        {children}
      </div>
    </div>
  );
}

export default function AnonymousReportPage() {
  const { orgSlug } = useParams<{ orgSlug: string }>();
  const [availability, setAvailability] = useState<Availability>('checking');
  const [submitted, setSubmitted] = useState(false);
  const [serverError, setServerError] = useState('');

  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<FormValues>({
    defaultValues: {
      title: '',
      description: '',
      incident_type: 'near_miss',
      date_of_incident: new Date().toISOString().slice(0, 10),
      location: '',
      immediate_action_taken: '',
      reporter_name: '',
      reporter_contact: '',
    },
  });

  useEffect(() => {
    let cancelled = false;
    axios.get(`/api/v1/public/report/${orgSlug}/`)
      .then(() => { if (!cancelled) setAvailability('available'); })
      .catch((err) => {
        if (cancelled) return;
        setAvailability(err?.response?.status === 404 ? 'unavailable' : 'error');
      });
    return () => { cancelled = true; };
  }, [orgSlug]);

  async function onSubmit(values: FormValues) {
    setServerError('');
    try {
      await axios.post(`/api/v1/public/report/${orgSlug}/`, values);
      setSubmitted(true);
    } catch {
      setServerError('Your report could not be sent. Check your connection and try again, or contact your safety team directly.');
    }
  }

  if (availability === 'checking') {
    return <Frame><p className="text-center text-sm text-neutral-600">Loading…</p></Frame>;
  }

  if (availability !== 'available') {
    return (
      <Frame>
        <div className="card space-y-2 p-6 text-center">
          <h1 className="text-2xl">
            {availability === 'unavailable' ? 'Anonymous reporting is not available' : 'Something went wrong'}
          </h1>
          <p className="text-sm text-neutral-700">
            {availability === 'unavailable'
              ? 'This organization does not accept anonymous reports through this page. Report safety concerns through the app or directly to your HSE team.'
              : 'The reporting page could not be loaded. Check your connection and try again.'}
          </p>
        </div>
      </Frame>
    );
  }

  if (submitted) {
    return (
      <Frame>
        <div className="card space-y-2 p-6 text-center">
          <h1 className="text-2xl">Report received</h1>
          <p className="text-sm text-neutral-700">
            Thank you. Your report has been received and will be reviewed by the safety team.
            You may close this page.
          </p>
        </div>
      </Frame>
    );
  }

  return (
    <Frame>
      <div className="space-y-2 text-center">
        <h1 className="text-[30px] font-medium">Report a safety concern</h1>
        <p className="text-sm text-neutral-700">
          This form is anonymous. You may leave your contact details if you want to be followed up.
        </p>
      </div>

      <form onSubmit={handleSubmit(onSubmit)} className="card space-y-5 p-6">
        <Input
          id="title"
          label="What happened?"
          required
          placeholder="Brief title"
          error={errors.title?.message}
          {...register('title', { required: 'Required' })}
        />
        <Textarea
          id="description"
          label="Description"
          required
          placeholder="Describe what happened in as much detail as you feel comfortable sharing…"
          error={errors.description?.message}
          {...register('description', { required: 'Required' })}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <Select id="incident_type" label="Type" required {...register('incident_type')}>
            {Object.entries(INCIDENT_TYPE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </Select>
          <Input
            id="date_of_incident"
            type="date"
            label="Date"
            required
            error={errors.date_of_incident?.message}
            {...register('date_of_incident', { required: 'Required' })}
          />
        </div>
        <Input id="location" label="Location" placeholder="Where did it happen?" {...register('location')} />
        <Textarea
          id="immediate_action_taken"
          label="Immediate action taken"
          rows={2}
          placeholder="Any steps taken straight after…"
          {...register('immediate_action_taken')}
        />

        <div className="space-y-3 border-t border-divider pt-4">
          <div>
            <p className="kicker">Optional · your contact details</p>
            <p className="mt-1 text-xs text-neutral-600">Leave blank to remain anonymous.</p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Input id="reporter_name" label="Name" {...register('reporter_name')} />
            <Input id="reporter_contact" label="Phone or email" {...register('reporter_contact')} />
          </div>
        </div>

        {serverError && (
          <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {serverError}
          </p>
        )}

        <Button type="submit" size="lg" className="w-full" loading={isSubmitting}>
          Send report
        </Button>
      </form>

      <p className="text-center text-xs text-neutral-600">
        Reports are reviewed by the organization's HSE team.
      </p>
    </Frame>
  );
}
