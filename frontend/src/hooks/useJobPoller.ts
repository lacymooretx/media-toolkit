import { useState, useEffect, useCallback } from 'react';
import type { JobStatus } from '../types';

type JobStatusFetcher = (jobId: string) => Promise<JobStatus>;

interface UseJobPollerOptions {
  onComplete?: (job: JobStatus) => void;
  onError?: (job: JobStatus) => void;
  pollInterval?: number;
}

export function useJobPoller(
  fetchStatus: JobStatusFetcher,
  options: UseJobPollerOptions = {}
) {
  const { onComplete, onError, pollInterval = 2000 } = options;
  const [jobs, setJobs] = useState<Map<string, JobStatus>>(new Map());
  const [activePolling, setActivePolling] = useState<Set<string>>(new Set());

  const addJob = useCallback((job: JobStatus) => {
    setJobs((prev) => new Map(prev).set(job.job_id, job));
    if (job.status === 'pending' || job.status === 'processing') {
      setActivePolling((prev) => new Set(prev).add(job.job_id));
    }
  }, []);

  const removeJob = useCallback((jobId: string) => {
    setJobs((prev) => {
      const next = new Map(prev);
      next.delete(jobId);
      return next;
    });
    setActivePolling((prev) => {
      const next = new Set(prev);
      next.delete(jobId);
      return next;
    });
  }, []);

  useEffect(() => {
    if (activePolling.size === 0) return;

    const interval = setInterval(async () => {
      for (const jobId of activePolling) {
        try {
          const status = await fetchStatus(jobId);
          setJobs((prev) => new Map(prev).set(jobId, status));

          if (status.status === 'completed') {
            setActivePolling((prev) => {
              const next = new Set(prev);
              next.delete(jobId);
              return next;
            });
            onComplete?.(status);
          } else if (status.status === 'failed') {
            setActivePolling((prev) => {
              const next = new Set(prev);
              next.delete(jobId);
              return next;
            });
            onError?.(status);
          }
        } catch (error) {
          console.error(`Error polling job ${jobId}:`, error);
        }
      }
    }, pollInterval);

    return () => clearInterval(interval);
  }, [activePolling, fetchStatus, pollInterval, onComplete, onError]);

  return {
    jobs: Array.from(jobs.values()),
    addJob,
    removeJob,
    isPolling: activePolling.size > 0,
  };
}
