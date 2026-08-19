import {
  ChangeEvent,
  FormEvent,
  ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { api } from '../lib/api';

type CandidateProfile = {
  candidate_id: string;
  personal_info?: { full_name?: string; email?: string; location?: string; headline?: string };
  education?: Array<{ degree?: string; institution?: string; field_of_study?: string; location?: string; start_date?: string; end_date?: string }>;
  experience?: Array<{ title?: string; company?: string; location?: string; is_current?: boolean; start_date?: string; end_date?: string; responsibilities?: string[]; key_achievements?: string[]; technologies_used?: string[] }>;
  projects?: Array<{ name?: string; description?: string; role?: string; highlights?: string[]; technologies_used?: string[] }>;
  skills?: Array<{ name?: string; category?: string; proficiency?: string; years_experience?: number }>;
  certifications?: Array<{ name?: string; issuing_organization?: string; issue_date?: string; expiration_date?: string }>;
  preferred_roles?: string[];
  preferred_locations?: string[];
};

type CurrentCandidateResponse = {
  candidate: CandidateProfile;
  last_updated: string;
};

type ProfileState = 'loading' | 'ready' | 'empty' | 'error';

function formatDate(value?: string) {
  if (!value) return 'Present';
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleDateString();
}

export default function ResumePage() {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadMessage, setUploadMessage] = useState<string | null>(null);
  const [profileState, setProfileState] = useState<ProfileState>('loading');
  const [currentProfile, setCurrentProfile] = useState<CurrentCandidateResponse | null>(null);

  const loadCurrentProfile = useCallback(async () => {
    setProfileState('loading');
    try {
      const response = await api.get<CurrentCandidateResponse>('/candidate/current');
      setCurrentProfile(response.data);
      setProfileState('ready');
    } catch (loadError: unknown) {
      const status = (loadError as { response?: { status?: number } })?.response?.status;
      setCurrentProfile(null);
      setProfileState(status === 404 ? 'empty' : 'error');
    }
  }, []);

  useEffect(() => {
    void loadCurrentProfile();
  }, [loadCurrentProfile]);

  const candidate = currentProfile?.candidate ?? null;
  const mostRecentExperience = useMemo(() => {
    if (!candidate?.experience?.length) return null;
    const current = candidate.experience.find((entry) => entry.is_current);
    if (current) return current;
    return [...candidate.experience].sort((left, right) =>
      (right.end_date ?? right.start_date ?? '').localeCompare(left.end_date ?? left.start_date ?? ''),
    )[0];
  }, [candidate]);

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    setSelectedFile(event.target.files?.[0] ?? null);
    setUploadError(null);
    setUploadMessage(null);
  };

  const handleUpload = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedFile) {
      setUploadError('Please choose a PDF resume file to upload.');
      return;
    }
    if (!selectedFile.name.toLowerCase().endsWith('.pdf')) {
      setUploadError('Only PDF resume uploads are supported by the backend endpoint.');
      return;
    }

    const formData = new FormData();
    formData.append('resume', selectedFile);
    setIsUploading(true);
    setUploadError(null);
    setUploadMessage(null);
    try {
      await api.post('/candidate/upload-resume', formData);
      await loadCurrentProfile();
      setUploadMessage('Resume replaced. The updated profile is now active for matching.');
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
    } catch (error: unknown) {
      setUploadError(
        error instanceof Error
          ? error.message
          : 'The resume upload request could not be completed.',
      );
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <section className="space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-xl font-semibold text-slate-900">Resume currently used for matching</h2>
            <p className="mt-2 text-sm text-slate-600">This is the latest persisted profile used by scheduled job evaluations.</p>
          </div>
          {profileState === 'ready' ? <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-800">Active for matching</span> : null}
        </div>

        {profileState === 'loading' ? <p className="mt-5 text-sm text-slate-600">Loading current profile...</p> : null}
        {profileState === 'empty' ? <p className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">No resume/profile currently used for matching</p> : null}
        {profileState === 'error' ? (
          <div className="mt-5 flex flex-wrap items-center gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
            <span>Failed to load current matching profile</span>
            <button type="button" onClick={() => void loadCurrentProfile()} className="rounded-lg border border-rose-300 px-3 py-1 font-medium">Retry</button>
          </div>
        ) : null}

        {profileState === 'ready' && candidate && currentProfile ? (
          <div className="mt-5 space-y-5">
            <div className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
              <Summary label="Profile ID"><span className="break-all">{candidate.candidate_id}</span></Summary>
              <Summary label="Candidate"><span>{candidate.personal_info?.full_name ?? 'Not provided'}</span><span className="block font-normal text-slate-600">{candidate.personal_info?.location ?? 'Location not provided'}</span></Summary>
              <Summary label="Education"><span>{candidate.education?.[0]?.degree ?? 'Not provided'}</span><span className="block font-normal text-slate-600">{candidate.education?.[0]?.institution ?? 'No institution listed'}</span></Summary>
              <Summary label="Last updated">{formatDate(currentProfile.last_updated)}</Summary>
            </div>

            <div className="grid gap-5 md:grid-cols-2">
              <section className="rounded-xl bg-slate-50 p-4">
                <h3 className="text-sm font-semibold text-slate-900">Most recent experience</h3>
                {mostRecentExperience ? (
                  <div className="mt-2 text-sm text-slate-700">
                    <div className="font-medium">{mostRecentExperience.title ?? 'Role not provided'}</div>
                    <div>{mostRecentExperience.company ?? 'Company not provided'}</div>
                    <div className="text-slate-500">{formatDate(mostRecentExperience.start_date)} – {formatDate(mostRecentExperience.end_date)}</div>
                  </div>
                ) : <p className="mt-2 text-sm text-slate-500">No experience listed.</p>}
              </section>
              <section className="rounded-xl bg-slate-50 p-4">
                <h3 className="text-sm font-semibold text-slate-900">Top skills</h3>
                <div className="mt-2 flex flex-wrap gap-2">
                  {candidate.skills?.length ? candidate.skills.slice(0, 8).map((skill, index) => (
                    <span key={`${skill.name ?? 'skill'}-${index}`} className="rounded-full bg-white px-3 py-1 text-xs font-medium text-slate-700 shadow-sm">{skill.name ?? 'Unnamed skill'}</span>
                  )) : <span className="text-sm text-slate-500">No skills listed.</span>}
                </div>
              </section>
            </div>

            <div className="grid gap-4 text-sm md:grid-cols-2">
              <div><span className="font-semibold text-slate-900">Preferred roles:</span> {candidate.preferred_roles?.join(', ') || 'Not provided'}</div>
              <div><span className="font-semibold text-slate-900">Preferred locations:</span> {candidate.preferred_locations?.join(', ') || 'Not provided'}</div>
            </div>

            <button type="button" onClick={() => fileInputRef.current?.click()} className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white">Replace resume</button>

            <details className="rounded-xl border border-slate-200">
              <summary className="cursor-pointer px-4 py-3 text-sm font-semibold text-slate-900">View extracted profile</summary>
              <div className="grid gap-6 border-t border-slate-200 p-4 md:grid-cols-2">
                <ProfileList title="Education" empty="No education listed.">
                  {candidate.education?.map((entry, index) => <ProfileEntry key={`${entry.institution ?? 'education'}-${index}`} title={entry.degree ?? 'Education'} subtitle={entry.institution}><p>{entry.field_of_study ?? 'Field not provided'}</p><p>{entry.location ?? 'Location not provided'}</p></ProfileEntry>)}
                </ProfileList>
                <ProfileList title="Experience" empty="No experience listed.">
                  {candidate.experience?.map((entry, index) => <ProfileEntry key={`${entry.company ?? 'experience'}-${index}`} title={entry.title ?? 'Experience'} subtitle={entry.company}>{entry.responsibilities?.length ? <ul className="list-disc pl-4">{entry.responsibilities.map((item) => <li key={item}>{item}</li>)}</ul> : null}</ProfileEntry>)}
                </ProfileList>
                <ProfileList title="Projects" empty="No projects listed.">
                  {candidate.projects?.map((entry, index) => <ProfileEntry key={`${entry.name ?? 'project'}-${index}`} title={entry.name ?? 'Project'} subtitle={entry.role}><p>{entry.description ?? 'No description provided.'}</p></ProfileEntry>)}
                </ProfileList>
                <ProfileList title="Skills" empty="No skills listed.">
                  {candidate.skills?.map((entry, index) => <ProfileEntry key={`${entry.name ?? 'skill'}-${index}`} title={entry.name ?? 'Skill'} subtitle={entry.category}><p>{entry.proficiency ?? 'Proficiency not provided'}</p></ProfileEntry>)}
                </ProfileList>
                <ProfileList title="Certifications" empty="No certifications listed.">
                  {candidate.certifications?.map((entry, index) => <ProfileEntry key={`${entry.name ?? 'certification'}-${index}`} title={entry.name ?? 'Certification'} subtitle={entry.issuing_organization} />)}
                </ProfileList>
              </div>
            </details>
          </div>
        ) : null}
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-xl font-semibold text-slate-900">Resume Upload</h2>
        <p className="mt-2 text-sm text-slate-600">Upload a PDF resume to replace the profile used by job matching.</p>
        <form onSubmit={handleUpload} className="mt-6 space-y-4">
          <label className="flex cursor-pointer flex-col gap-2 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-4 text-sm text-slate-700">
            <span className="font-medium">Choose PDF file</span>
            <input ref={fileInputRef} type="file" accept="application/pdf" onChange={handleFileChange} className="text-xs" />
          </label>
          <div className="flex items-center gap-3">
            <button type="submit" disabled={!selectedFile || isUploading} className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:bg-slate-400">{isUploading ? 'Processing resume…' : 'Upload and Extract'}</button>
            {selectedFile ? <span className="text-sm text-slate-600">Selected: {selectedFile.name}</span> : null}
          </div>
        </form>
        {isUploading ? <div className="mt-4 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-800">Uploading and extracting resume profile…</div> : null}
        {uploadError ? <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{uploadError}</div> : null}
        {uploadMessage ? <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{uploadMessage}</div> : null}
      </div>
    </section>
  );
}

function Summary({ label, children }: { label: string; children: ReactNode }) {
  return <div><div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</div><div className="mt-1 font-medium text-slate-900">{children}</div></div>;
}

function ProfileList({ title, empty, children }: { title: string; empty: string; children?: ReactNode }) {
  const entries = Array.isArray(children) ? children.filter(Boolean) : children;
  const hasEntries = Array.isArray(entries) ? entries.length > 0 : Boolean(entries);
  return <section><h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">{title}</h3><div className="mt-2 space-y-2">{hasEntries ? entries : <p className="text-sm text-slate-500">{empty}</p>}</div></section>;
}

function ProfileEntry({ title, subtitle, children }: { key?: string; title: string; subtitle?: string; children?: ReactNode }) {
  return <article className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700"><div className="font-medium text-slate-900">{title}</div>{subtitle ? <div>{subtitle}</div> : null}{children ? <div className="mt-2">{children}</div> : null}</article>;
}
