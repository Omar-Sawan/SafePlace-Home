import {test} from 'node:test';
import assert from 'node:assert/strict';
import {noticeForResponse,errorNotice} from '../src/actionFeedback.ts';
test('rejected and failed execution never appear successful',()=>{for(const v of [{status:'not_executed'},{status:'failed'},{status:'answered',result:{status:'failed'}}])assert.equal(noticeForResponse(v).tone,'error');});
test('waiting for Pi is distinct from completion',()=>{assert.equal(noticeForResponse({status:'queued'}).title,'Request sent');assert.equal(noticeForResponse({status:'acknowledged'}).title,'Pi acknowledged the request');});
test('simulation and unlock remain explicit',()=>{assert.equal(noticeForResponse({status:'state_verified',mode:'simulation'}).title,'Simulation completed');assert.equal(noticeForResponse({status:'awaiting_confirmation'}).tone,'warning');});
test('saved settings and missing responses are distinct',()=>{assert.equal(noticeForResponse({enabled:true},'Rule saved').title,'Rule saved');assert.equal(noticeForResponse(null).tone,'error');assert.equal(errorNotice(new Error('Connection interrupted')).message,'Connection interrupted');});
