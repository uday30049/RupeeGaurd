import Link from "next/link";
import {
  BrainCircuit,
  PlusCircle,
  Database,
  ListTodo,
  Lightbulb,
  MessageSquare,
  ArrowRight,
} from "lucide-react";

const features = [
  {
    title: "Personal Assistant",
    description:
      "Ask questions about your saved information and get answers using relevant context.",
    href: "/assistant",
    icon: MessageSquare,
  },
  {
    title: "Add Information",
    description:
      "Save notes and other information for your personal knowledge base.",
    href: "/add-information",
    icon: PlusCircle,
  },
  {
    title: "My Information",
    description:
      "Browse and manage information you've saved.",
    href: "/my-information",
    icon: Database,
  },
  {
    title: "Action Center",
    description:
      "Review pending actions, commitments and important follow-ups.",
    href: "/actions",
    icon: ListTodo,
  },
  {
    title: "Personal Insights",
    description:
      "Discover useful connections and insights across your records.",
    href: "/insights",
    icon: Lightbulb,
  },
];

export default function HomePage() {
  return (
    <div className="max-w-7xl mx-auto space-y-8">
      <section className="bg-white border border-slate-200 rounded-2xl p-8 lg:p-10">
        <div className="flex items-center gap-3 mb-5">
          <div className="p-3 bg-purple-100 rounded-xl">
            <BrainCircuit className="w-7 h-7 text-purple-700" />
          </div>

          <span className="text-sm font-semibold text-purple-700">
            Your personal knowledge assistant
          </span>
        </div>

        <h1 className="text-3xl font-bold text-slate-900">
          Welcome to Recall
        </h1>

        <p className="text-slate-600 mt-3 max-w-2xl leading-relaxed">
          Your personal information, connected. Save important details,
          explore relationships between records, and ask questions about
          the information that matters to you.
        </p>

        <div className="flex flex-wrap gap-3 mt-7">
          <Link
            href="/assistant"
            className="inline-flex items-center gap-2 bg-purple-600 hover:bg-purple-700 text-white px-5 py-3 rounded-lg text-sm font-medium transition"
          >
            Open Assistant
            <ArrowRight className="w-4 h-4" />
          </Link>

          <Link
            href="/add-information"
            className="inline-flex items-center gap-2 border border-slate-300 hover:bg-slate-50 text-slate-700 px-5 py-3 rounded-lg text-sm font-medium transition"
          >
            <PlusCircle className="w-4 h-4" />
            Add Information
          </Link>
        </div>
      </section>

      <section>
        <div className="mb-5">
          <h2 className="text-xl font-bold text-slate-900">
            Your Workspace
          </h2>
          <p className="text-sm text-slate-500 mt-1">
            Choose what you'd like to do.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {features.map((feature) => {
            const Icon = feature.icon;

            return (
              <Link
                key={feature.href}
                href={feature.href}
                className="group bg-white border border-slate-200 rounded-xl p-6 hover:border-purple-300 hover:shadow-sm transition"
              >
                <div className="flex items-center justify-between">
                  <div className="p-3 bg-purple-50 rounded-lg">
                    <Icon className="w-6 h-6 text-purple-700" />
                  </div>

                  <ArrowRight className="w-5 h-5 text-slate-300 group-hover:text-purple-600 transition" />
                </div>

                <h3 className="font-semibold text-slate-900 mt-5">
                  {feature.title}
                </h3>

                <p className="text-sm text-slate-500 mt-2 leading-relaxed">
                  {feature.description}
                </p>
              </Link>
            );
          })}
        </div>
      </section>
    </div>
  );
}