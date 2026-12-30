import { z } from "zod";
import { api, cache } from "./api";
import { Panel, Notice, useAction } from "./common";
import { Button } from "./components/ui/button";

export const liveRule = z.object({
  name:z.string(), version:z.string(), owner:z.string(), reminder:z.boolean(), urgent:z.boolean(),
  missing:z.object({field_id:z.string(),prompt:z.string(),type:z.string(),constraint:z.string()}).array(),
});

export function FollowUp({id,rule}:{id:string;rule:z.infer<typeof liveRule>}) {
  const action = useAction();
  return <Panel title={rule.name+" · "+rule.version}>
    <p>{rule.owner}</p>
    {rule.reminder && <p role="status">Reminder · Your response is still needed. Your report remains on file.</p>}
    {rule.urgent && <p>Flagged for urgent review while we wait for your reply.</p>}
    <Notice error={action.error}/>
    {rule.missing.length>0 && <form onSubmit={e=>{
      e.preventDefault();
      const data=new FormData(e.currentTarget);
      const answers:Record<string,string|number|boolean>={};
      for (const f of rule.missing) {
        const text=String(data.get(f.field_id)??"").trim();
        if(text) answers[f.field_id]=f.type==="integer"?Number(text):f.type==="boolean"?text==="true":text;
      }
      if(Object.keys(answers).length) void action.act(async()=>{
        await api("/live/mine/"+id,z.object({saved:z.literal(true)}),{method:"POST",body:{version:rule.version,answers}});
        await cache.invalidateQueries();
      });
    }}>
      <p>Required details · Save what you know and return later.</p>
      {rule.missing.map(f=>{
        const [min,max]=f.constraint.split("..");
        return <label key={f.field_id}>{f.prompt}
          {f.type==="enum"||f.type==="boolean"?<select name={f.field_id}>
            <option value="">Select an answer</option>
            {(f.type==="boolean"?["true","false"]:f.constraint.split("|")).map(v=>
              <option key={v} value={v}>{v==="true"?"Yes":v==="false"?"No":v}</option>)}
          </select>:f.type==="integer"?<input name={f.field_id} type="number" min={min} max={max} step={1}/>:
            <input name={f.field_id} maxLength={500}/>}
        </label>;
      })}
      <Button disabled={action.pending}>Save details</Button>
    </form>}
  </Panel>;
}
