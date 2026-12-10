import React from 'react';

import { SessionItem } from '../types';

import { api } from '../api/client';



import {

  Activity,

  Layers,

  Database,

  ArrowRight,

  CheckCircle,

  Radio,

  FileSearch,

  Search,

  ChevronRight,

  Play,

} from 'lucide-react';



import {

  formatUtcTimestamp,

  getRunStatusBadge,

  truncateUuid

} from '../utils/formatters';



interface OverviewPageProps {

  sessions: SessionItem[];

  backendConnected: boolean;

  onExploreSession: (session: SessionItem) => void;

  onNavigateToSessions: () => void;

}



export const OverviewPage: React.FC<OverviewPageProps> = ({

  sessions,

  backendConnected,

  onExploreSession,

  onNavigateToSessions,

}) => {



  const totalSessions = sessions.length;



  const completedSessions = sessions.filter(

    (s) => s.run_status === 'COMPLETE'

  ).length;



  const noClosureSessions = sessions.filter(

    (s) => !s.closure_present

  ).length;



  const latestSession =

    sessions.length > 0

      ? sessions[sessions.length - 1]

      : null;



  const latestTime = latestSession

    ? formatUtcTimestamp(latestSession.started_at_utc)

    : null;



  return (



    <div className="space-y-6">



      {/* Welcome section */}

      <div className="p-6 sm:p-8 rounded-2xl bg-gradient-to-r from-cyber-900 via-cyber-850 to-cyber-900 border border-cyber-700 shadow-xl relative overflow-hidden">



        <div className="absolute right-0 top-0 w-96 h-96 bg-cyan-500/5 rounded-full blur-3xl pointer-events-none" />



        <div className="relative z-10 space-y-4 max-w-3xl mx-auto text-center">



          <div className="flex items-center justify-center space-x-2">



            <span className="flex h-2.5 w-2.5 relative">



              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-75" />



              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-cyan-500" />



            </span>



            <span className="text-xs font-mono font-semibold tracking-wider uppercase text-cyan-400">

              AI Activity Monitoring

            </span>



          </div>



          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">

            AI Insight — Activity Dashboard

          </h1>



          <p className="text-base text-slate-300 leading-relaxed">

            See what your AI is doing, review its decisions,

            and independently check whether its actions

            produced the expected results.

          </p>



          <div className="pt-4 flex justify-center">

            <a

              href={`${api.getBaseUrl()}/demo`}

              className="w-28 h-28 rounded-full flex flex-col items-center justify-center gap-1.5 bg-cyan-700 bg-gradient-to-br from-cyan-600 to-indigo-600 hover:from-cyan-500 hover:to-indigo-500 text-white font-bold text-sm shadow-xl shadow-cyan-500/25 ring-4 ring-cyan-500/20 hover:scale-105 transition-all"

            >

              <Play className="w-7 h-7 fill-current ml-0.5" />

              <span>Run AI</span>

            </a>

          </div>



          <div className="pt-2 flex flex-wrap justify-center gap-3">



            {latestSession && (



              <button

                type="button"

                onClick={() => onExploreSession(latestSession)}

                className="flex items-center space-x-2 px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-cyber-950 font-semibold text-xs transition-colors shadow-lg shadow-cyan-500/20"

              >



                <FileSearch className="w-4 h-4" />



                <span>

                  View Latest Activity ({latestSession.scenario_id}

                  {latestTime?.date ? ` • ${latestTime.date}` : ''})

                </span>



                <ArrowRight className="w-3.5 h-3.5" />



              </button>



            )}



            <button

              type="button"

              onClick={onNavigateToSessions}

              className="flex items-center space-x-2 px-4 py-2 rounded-xl bg-cyber-800 hover:bg-cyber-700 text-white font-medium text-xs border border-cyber-700 transition-colors"

            >



              <span>

                View All Sessions ({totalSessions})

              </span>



            </button>



          </div>



        </div>



      </div>



      {/* Session statistics */}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">



        <div className="p-4 rounded-xl bg-cyber-900 border border-cyber-700">



          <div className="flex items-center justify-between text-slate-400 mb-2">



            <span className="text-[11px] font-mono uppercase">

              Total Sessions

            </span>



            <Database className="w-4 h-4 text-cyan-400" />



          </div>



          <div className="text-2xl font-bold font-mono text-white">

            {totalSessions}

          </div>



          <p className="text-[11px] text-slate-500 font-mono mt-1">

            Recorded AI and test sessions

          </p>



        </div>



        <div className="p-4 rounded-xl bg-cyber-900 border border-cyber-700">



          <div className="flex items-center justify-between text-slate-400 mb-2">



            <span className="text-[11px] font-mono uppercase">

              Reported Finished

            </span>



            <CheckCircle className="w-4 h-4 text-emerald-400" />



          </div>



          <div className="text-2xl font-bold font-mono text-emerald-400">

            {completedSessions}

          </div>



          <p className="text-[11px] text-slate-500 font-mono mt-1">

            A reported ending does not prove the action succeeded.

            Check verification separately.

          </p>



        </div>



        <div className="p-4 rounded-xl bg-cyber-900 border border-cyber-700">



          <div className="flex items-center justify-between text-slate-400 mb-2">



            <span className="text-[11px] font-mono uppercase">

              No Recorded Ending

            </span>



            <Activity className="w-4 h-4 text-cyan-400" />



          </div>



          <div className="text-2xl font-bold font-mono text-cyan-400">

            {noClosureSessions}

          </div>



          <p className="text-[11px] text-slate-500 font-mono mt-1">



            {backendConnected

              ? 'May include active runs or missing ending records'

              : 'Last known count (cached)'}



          </p>



        </div>



        <div className="p-4 rounded-xl bg-cyber-900 border border-cyber-700">



          <div className="flex items-center justify-between text-slate-400 mb-2">



            <span className="text-[11px] font-mono uppercase">

              System Status

            </span>



            <Radio

              className={`w-4 h-4 ${

                backendConnected

                  ? 'text-emerald-400'

                  : 'text-rose-400'

              }`}

            />



          </div>



          <div className="text-sm font-bold font-mono text-white flex items-center space-x-2">



            <span

              className={`w-2 h-2 rounded-full ${

                backendConnected

                  ? 'bg-emerald-400'

                  : 'bg-rose-400'

              }`}

            />



            <span>

              {backendConnected ? 'Online' : 'Disconnected'}

            </span>



          </div>



          <p className="text-[11px] text-slate-500 font-mono mt-1">

            Connection to the recording system

          </p>



        </div>



      </div>



      {/* Explanation of project features */}

      <div className="p-6 rounded-xl bg-cyber-900 border border-cyber-700 space-y-4">



        <div className="flex items-center justify-between border-b border-cyber-750 pb-3">



          <div className="flex items-center space-x-2">



            <Layers className="w-4 h-4 text-cyan-400" />



            <h3 className="text-sm font-semibold text-white tracking-wide">

              How AI Insight Works

            </h3>



          </div>



          <span className="text-xs font-mono text-slate-400">

            Project Features

          </span>



        </div>



        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm">



          <div className="p-4 rounded-lg bg-cyber-950 border border-cyber-800 space-y-2">



            <div className="flex items-center space-x-2 text-cyan-400 font-semibold">



              <span className="w-5 h-5 rounded bg-cyan-950 border border-cyan-800 flex items-center justify-center text-[10px]">

                1

              </span>



              <span>Monitor AI</span>



            </div>



            <p className="text-slate-400 text-[11px] leading-relaxed">

              See recorded AI and test sessions and their

              reported status.

            </p>



          </div>



          <div className="p-4 rounded-lg bg-cyber-950 border border-cyber-800 space-y-2">



            <div className="flex items-center space-x-2 text-teal-400 font-semibold">



              <span className="w-5 h-5 rounded bg-teal-950 border border-teal-800 flex items-center justify-center text-[10px]">

                2

              </span>



              <span>Review Activity</span>



            </div>



            <p className="text-slate-400 text-[11px] leading-relaxed">

              Follow each recorded action in the order

              it happened.

            </p>



          </div>



          <div className="p-4 rounded-lg bg-cyber-950 border border-cyber-800 space-y-2">



            <div className="flex items-center space-x-2 text-violet-400 font-semibold">



              <span className="w-5 h-5 rounded bg-violet-950 border border-violet-800 flex items-center justify-center text-[10px]">

                3

              </span>



              <span>Review Decisions</span>



            </div>



            <p className="text-slate-400 text-[11px] leading-relaxed">

              See which actions were approved or blocked

              and inspect the evidence.

            </p>



          </div>



          <div className="p-4 rounded-lg bg-cyber-950 border border-cyber-800 space-y-2">



            <div className="flex items-center space-x-2 text-emerald-400 font-semibold">



              <span className="w-5 h-5 rounded bg-emerald-950 border border-emerald-800 flex items-center justify-center text-[10px]">

                4

              </span>



              <span>Check Record Integrity</span>



            </div>



            <p className="text-slate-400 text-[11px] leading-relaxed">

              Check the stored records for detectable changes.

            </p>



          </div>



        </div>



      </div>



      {/* Recent activity table */}

      {sessions.length > 0 && (



        <div className="p-6 rounded-xl bg-cyber-900 border border-cyber-700 space-y-4">



          <div className="flex items-center justify-between border-b border-cyber-750 pb-3">



            <div className="flex items-center space-x-2">



              <Search className="w-4 h-4 text-cyan-400" />



              <h3 className="text-sm font-semibold text-white tracking-wide">

                Recent AI and Test Sessions

              </h3>



            </div>



            <button

              type="button"

              onClick={onNavigateToSessions}

              className="text-xs font-mono text-cyan-400 hover:text-cyan-300 flex items-center space-x-1"

            >



              <span>View all ({totalSessions})</span>



              <ArrowRight className="w-3 h-3" />



            </button>



          </div>



          <div className="overflow-x-auto">



            <table className="w-full text-left font-mono text-xs">



              <thead>



                <tr className="border-b border-cyber-800 text-slate-400 text-[11px]">



                  <th className="pb-2 font-medium">

                    SCENARIO

                  </th>



                  <th className="pb-2 font-medium">

                    SESSION ID

                  </th>



                  <th className="pb-2 font-medium">

                    REQUEST SOURCE

                  </th>



                  <th className="pb-2 font-medium">

                    STARTED (UTC)

                  </th>



                  <th className="pb-2 font-medium">

                    STATUS

                  </th>



                  <th className="pb-2 font-medium text-right">

                    ACTION

                  </th>



                </tr>



              </thead>



              <tbody className="divide-y divide-cyber-800/60">



                {sessions.slice(-4).reverse().map((session) => {



                  const statusBadge = getRunStatusBadge(

                    session.run_status,

                    session.closure_present

                  );



                  const time = formatUtcTimestamp(

                    session.started_at_utc

                  );



                  return (



                    <tr

                      key={session.session_id}

                      className="hover:bg-cyber-850/60 transition-colors group cursor-pointer"

                      onClick={() => onExploreSession(session)}

                    >



                      <td className="py-3 font-semibold text-white group-hover:text-cyan-300">



                        {session.scenario_id}



                      </td>



                      <td

                        className="py-3 text-slate-400 text-[11px]"

                        title={session.session_id}

                      >



                        {truncateUuid(session.session_id)}



                      </td>



                      <td className="py-3">



                        <span className="px-2 py-0.5 rounded bg-cyber-800 text-slate-300 text-[10px]">



                          {session.input_mode === 'MODEL'

                            ? 'Real AI'

                            : session.input_mode === 'SCRIPTED'

                              ? 'Scripted test'

                              : session.input_mode}



                        </span>



                      </td>



                      <td className="py-3 text-slate-400 text-[11px]">



                        {time.date} {time.time}



                      </td>



                      <td className="py-3">



                        <span

                          className={`px-2 py-0.5 rounded border text-[10px] font-semibold ${statusBadge.badgeClass}`}

                        >



                          {statusBadge.label}



                        </span>



                      </td>



                      <td className="py-3 text-right">



                        <button

                          type="button"

                          onClick={(event) => {

                            event.stopPropagation();

                            onExploreSession(session);

                          }}

                          aria-label={`Inspect session ${session.scenario_id}, ${session.session_id}`}

                          className="inline-flex items-center text-cyan-400 hover:text-cyan-300 text-[11px] font-medium rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-400"

                        >



                          <span>View details</span>



                          <ChevronRight className="w-3 h-3 ml-0.5" />



                        </button>



                      </td>



                    </tr>



                  );



                })}



              </tbody>



            </table>



          </div>



        </div>



      )}



    </div>



  );



};