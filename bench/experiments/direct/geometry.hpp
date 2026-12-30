#pragma once
#include "eiface.h"

namespace lab {
struct Shape {
    float low[3],high[3],origin[3],axis[3][3];
    bool turned;
};

// Capture on the server thread. The result contains no SDK references.
inline void capture(ICollideable& collision,Shape& out) {
    const Vector& low=collision.OBBMins();
    const Vector& high=collision.OBBMaxs();
    for(int i=0;i<3;++i){
        out.low[i]=low[i];
        out.high[i]=high[i];
    }
    const auto kind=collision.GetSolid();
    out.turned=false;
    if(kind!=SOLID_BBOX && kind!=SOLID_NONE && !(collision.GetSolidFlags() & FSOLID_FORCE_WORLD_ALIGNED)){
        const QAngle& a=collision.GetCollisionAngles();
        out.turned=a.x!=0.0f || a.y!=0.0f || a.z!=0.0f;
    }
    if(out.turned){
        const auto& m=collision.CollisionToWorldTransform();
        for(int j=0;j<3;++j){
            out.origin[j]=m[j][3];
            for(int k=0;k<3;++k) out.axis[j][k]=m[k][j];
        }
    }else{
        const Vector& origin=collision.GetCollisionOrigin();
        for(int i=0;i<3;++i) out.origin[i]=origin[i];
    }
}

// Operates only on a copied shape. Reject nonfinite inputs at the API boundary.
inline bool hits(const Shape& s,const float* center,float radius){
    const float x=center[0]-s.origin[0];
    const float y=center[1]-s.origin[1];
    const float z=center[2]-s.origin[2];
    float v[3]={x,y,z};
    if(s.turned) {
        for(int i=0;i<3;++i) v[i]=s.axis[i][0]*x+s.axis[i][1]*y+s.axis[i][2]*z;
    }
    float dist=0.0f;
    for(int i=0;i<3;++i) {
        if(v[i]<s.low[i]){
            const float d=v[i]-s.low[i];
            dist+=d*d;
        }else if(v[i]>s.high[i]){
            const float d=s.high[i]-v[i];
            dist+=d*d;
        }
    }
    return dist<radius*radius;
}
}
