using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.Serialization.Json;
using System.Security.Cryptography;
using System.Text;
using System.Xml;

namespace LayerDesk {
// Explicit canonical encoding shared by the version 1 fact contract.
internal static class NativeFactJson {
    internal sealed class SourceObject:Dictionary<string,object> {
        internal readonly List<string> SourceOrder=new List<string>();
        internal void AddProperty(string name,object value){Add(name,value);SourceOrder.Add(name);}
    }
    internal static object Read(byte[] bytes){
        using(var input=JsonReaderWriterFactory.CreateJsonReader(bytes,XmlDictionaryReaderQuotas.Max)){
            input.MoveToContent();
            var result=ReadValue(input,0);
            if(input.MoveToContent()!=XmlNodeType.None)throw new InvalidDataException("Trailing native JSON.");
            return result;
        }
    }
    internal static object Read(string text){return Read(new UTF8Encoding(false,true).GetBytes(text.TrimStart('\uFEFF')));}
    static object ReadValue(XmlDictionaryReader input,int depth){
        if(depth>96||input.NodeType!=XmlNodeType.Element)throw new InvalidDataException("Invalid native JSON value.");
        switch(input.GetAttribute("type")){
            case "object":
            case "array":
                bool map=input.GetAttribute("type")=="object";
                var dictionary=new SourceObject();
                var list=new List<object>();
                bool empty=input.IsEmptyElement;
                input.ReadStartElement();
                if(!empty){
                    while(input.MoveToContent()==XmlNodeType.Element){
                        string name=input.GetAttribute("item")??input.LocalName;
                        object child=ReadValue(input,depth+1);
                        if(map)dictionary.AddProperty(name,child);else list.Add(child);
                    }
                    input.ReadEndElement();
                }
                return map?(object)dictionary:list;
            case "null":input.ReadElementContentAsString();return null;
            case "boolean":return input.ReadElementContentAsString()=="true";
            case "number":
                string number=input.ReadElementContentAsString();
                long integer;decimal real;
                if(Int64.TryParse(number,NumberStyles.AllowLeadingSign,CultureInfo.InvariantCulture,out integer))return integer;
                if(Decimal.TryParse(number,NumberStyles.Float,CultureInfo.InvariantCulture,out real))return real;
                throw new InvalidDataException("Unsupported native JSON number.");
            default:return input.ReadElementContentAsString();
        }
    }
    internal static string Encode(object value){
        var output=new StringBuilder();Write(output,value);return output.ToString();
    }
    static void Write(StringBuilder b,object value){
        if(value==null){b.Append("null");return;}
        var s=value as string;
        if(s!=null){Quote(b,s);return;}
        if(value is bool){b.Append((bool)value?"true":"false");return;}
        var dictionary=value as IDictionary<string,object>;
        if(dictionary!=null){
            b.Append('{');bool first=true;
            foreach(var entry in dictionary.OrderBy(x=>x.Key,StringComparer.Ordinal)){
                if(!first)b.Append(',');first=false;Quote(b,entry.Key);b.Append(':');Write(b,entry.Value);
            }
            b.Append('}');return;
        }
        var array=value as IEnumerable;
        if(array!=null){
            b.Append('[');bool first=true;
            foreach(var item in array){if(!first)b.Append(',');first=false;Write(b,item);}
            b.Append(']');return;
        }
        if(value is int||value is long||value is decimal){
            b.Append(Convert.ToString(value,CultureInfo.InvariantCulture));return;
        }
        throw new InvalidDataException("Unsupported fact JSON field.");
    }
    static void Quote(StringBuilder b,string s){
        b.Append('"');
        foreach(char c in s)switch(c){
            case '"': b.Append("\\\"");break;
            case '\\':b.Append("\\\\");break;
            case '\b':b.Append("\\b");break;
            case '\f':b.Append("\\f");break;
            case '\n':b.Append("\\n");break;
            case '\r':b.Append("\\r");break;
            case '\t':b.Append("\\t");break;
            default:if(c<32||c>=127)b.Append("\\u").Append(((int)c).ToString("x4",CultureInfo.InvariantCulture));else b.Append(c);break;
        }
        b.Append('"');
    }
    internal static string Hash(byte[] bytes){
        using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-","").ToLowerInvariant();
    }
    internal static string Hash(object value){return Hash(Encoding.ASCII.GetBytes(Encode(value)));}
}
}
